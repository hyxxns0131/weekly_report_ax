"""PC끼리 작업 공유 (core/sync, 12/12 HS).

PC 두 대는 임시 폴더 두 개로, Supabase는 가짜 표로 흉내 낸다.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.core.config import get_settings
from app.core.schema import MailDraft, RawItem, Selection
from app.core.storage import local_db, repo
from app.core.sync import engine, remote

NAMES = {"C001": "A기업", "C002": "B기업"}


class FakeRemote:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict[str, Any]] = {}
        self.clock = datetime(2026, 12, 12, tzinfo=UTC)

    def changed_since(self, since: str | None) -> list[dict[str, Any]]:
        rows = sorted(self.rows.values(), key=lambda r: r["updated_at"])
        return [r for r in rows if since is None or r["updated_at"] >= since]

    def put(self, rows: list[dict[str, Any]]) -> None:
        for r in rows:
            self.clock += timedelta(seconds=1)
            row = json.loads(json.dumps(r))  # jsonb처럼 한 번 오간다
            row["updated_at"] = self.clock.isoformat()
            self.rows[(r["tbl"], r["gkey"])] = row


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeRemote:
    f = FakeRemote()
    monkeypatch.setattr(remote, "changed_since", f.changed_since)
    monkeypatch.setattr(remote, "put", f.put)
    monkeypatch.setattr(engine, "enabled", lambda: True)
    monkeypatch.setattr(engine, "names_loader", lambda: NAMES)
    return f


class Pc:
    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root = root
        self.mp = monkeypatch
        root.mkdir()
        with self.use():
            local_db.init_db()

    def use(self) -> "_Use":
        return _Use(self)


class _Use:
    def __init__(self, pc: Pc) -> None:
        self.pc = pc

    def __enter__(self) -> None:
        self.pc.mp.setenv("DATA_DIR", str(self.pc.root))
        self.pc.mp.setenv("LOCAL_DB_PATH", str(self.pc.root / "weekly.db"))
        get_settings.cache_clear()

    def __exit__(self, *_: object) -> None:
        get_settings.cache_clear()


@pytest.fixture
def pcs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Pc, Pc]]:
    yield Pc(tmp_path / "a", monkeypatch), Pc(tmp_path / "b", monkeypatch)
    get_settings.cache_clear()


def _sync(pc: Pc) -> engine.SyncStatus:
    with pc.use():
        return engine.run_once()


def _item(run_id: int) -> RawItem:
    return RawItem(
        id="manual:1",
        run_id=run_id,
        source="manual",
        title="부적합 1건",
        body="원문",
        collected_at=datetime(2026, 12, 8, 9, 0),
    )


def test_collect_and_judgement_reach_other_pc(fake: FakeRemote, pcs: tuple[Pc, Pc]) -> None:
    a, b = pcs
    with b.use():  # B는 주차 번호가 다르게 시작한다
        local_db.create_run("2026-11-30", created_by="b")
    with a.use():
        run = local_db.create_run("2026-12-07", created_by="a")
        repo.save_raw(_item(run.id))
        repo.save_selection(
            Selection(
                item_id="manual:1",
                ai_label="review_needed",
                ai_category="unfit",
                ai_reason="",
                evidence_quote="",
            )
        )
    _sync(a)
    st = _sync(b)
    assert st.pulled > 0
    with b.use():
        b_run = [r for r in local_db.list_runs() if r.period_start == run.period_start][0]
        assert b_run.id != run.id  # PC마다 번호는 달라도 같은 주차
        items = repo.list_raw(b_run.id)
        assert [x.id for x in items] == ["manual:1"]
        # B에서 담당자가 '관련'으로 확정
        sel = repo.get_selection("manual:1")
        assert sel is not None
        repo.save_selection(sel.model_copy(update={"final_label": "relevant", "reviewed_by": "b"}))
    _sync(b)
    _sync(a)
    with a.use():
        got = repo.get_selection("manual:1")
        assert got is not None and str(got.final_label) in {"relevant", "Label.relevant"}


def test_mail_body_goes_up_with_pseudonym(fake: FakeRemote, pcs: tuple[Pc, Pc]) -> None:
    a, b = pcs
    with a.use():
        run = local_db.create_run("2026-12-07", created_by="a")
        d = repo.upsert_draft(
            MailDraft(
                id=0,
                run_id=run.id,
                kind="customer",
                customer_id="C001",
                subject="A기업 안내",
                ai_body="A기업 담당자님께",
            )
        )
        repo.approve_draft(d.id, "a")
    _sync(a)
    up = json.dumps(list(fake.rows.values()), ensure_ascii=False)
    assert "A기업" not in up and "[C001]" in up  # Supabase에는 실명이 없다
    _sync(b)
    with b.use():
        b_run = local_db.latest_run()
        assert b_run is not None
        drafts = repo.list_drafts(b_run.id)
        assert len(drafts) == 1
        assert drafts[0].subject == "A기업 안내"
        assert drafts[0].approved_by == "a"
    # A에서 지우면 B에서도 지워진다
    with a.use():
        repo.delete_draft(d.id)
    _sync(a)
    _sync(b)
    with b.use():
        assert repo.list_drafts(b_run.id) == []


def test_run_keyed_file_follows_week(fake: FakeRemote, pcs: tuple[Pc, Pc]) -> None:
    a, b = pcs
    with b.use():
        local_db.create_run("2026-11-30", created_by="b")
    with a.use():
        run = local_db.create_run("2026-12-07", created_by="a")
        (a.root / "b1_reannounce.json").write_text(
            json.dumps({str(run.id): ["law:1"]}), encoding="utf-8"
        )
    _sync(a)
    _sync(b)
    with b.use():
        b_run = [r for r in local_db.list_runs() if r.period_start == run.period_start][0]
        data = json.loads((b.root / "b1_reannounce.json").read_text(encoding="utf-8"))
        assert data == {str(b_run.id): ["law:1"]}


def test_local_edit_not_overwritten_before_push(fake: FakeRemote, pcs: tuple[Pc, Pc]) -> None:
    """이 PC에서 고친 뒤 아직 안 올린 값은 받기가 덮어쓰지 않는다."""
    a, b = pcs
    with a.use():
        run = local_db.create_run("2026-12-07", created_by="a")
        repo.save_report(run.id, {"v": "a1"})
    _sync(a)
    _sync(b)
    with b.use():
        b_run = local_db.latest_run()
        assert b_run is not None
        repo.save_report(b_run.id, {"v": "b2"})
    with a.use():
        repo.save_report(run.id, {"v": "a2"})
    _sync(a)  # A 값이 먼저 올라감
    _sync(b)  # B는 고친 값이 있으니 B 값을 올린다
    with b.use():
        assert repo.get_report(b_run.id) == {"v": "b2"}
    _sync(a)
    with a.use():
        assert repo.get_report(run.id) == {"v": "b2"}


def test_off_without_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")
    get_settings.cache_clear()
    try:
        assert engine.enabled() is False
        assert engine.status().enabled is False
    finally:
        get_settings.cache_clear()


def test_pull_even_without_customer_list(
    fake: FakeRemote, pcs: tuple[Pc, Pc], monkeypatch: pytest.MonkeyPatch
) -> None:
    """고객사 목록을 못 읽는 PC도 받기는 한다. 올리기만 쉰다."""
    a, b = pcs
    with a.use():
        run = local_db.create_run("2026-12-07", created_by="a")
        repo.save_raw(_item(run.id))
    _sync(a)

    def broken() -> dict[str, str]:
        raise RuntimeError("드라이브 로그인 필요")

    monkeypatch.setattr(engine, "names_loader", broken)
    st = _sync(b)
    assert st.pulled > 0 and st.pushed == 0 and st.last_error
    with b.use():
        b_run = local_db.latest_run()
        assert b_run is not None
        assert [x.id for x in repo.list_raw(b_run.id)] == ["manual:1"]


def _old_style_run(start: str, end: str) -> int:
    """12/7 이전 방식(월~일)처럼 기간을 직접 넣은 실행."""
    with local_db.connect() as c:
        cur = c.execute(
            "INSERT INTO weekly_run (reference_date, period_start, period_end, week_label,"
            " created_by, created_at) VALUES (?,?,?,?,?,?)",
            (start, start, end, "2026년 12월 2주차", "x", "2026-12-07T09:00:00+09:00"),
        )
        return int(cur.lastrowid or 0)


def test_same_week_with_different_start_is_one_week(fake: FakeRemote, pcs: tuple[Pc, Pc]) -> None:
    """A는 12/7~12/13(옛 방식), B는 12/5~12/11로 만든 같은 주 → 공유하면 한 주로 본다."""
    a, b = pcs
    with a.use():
        a_run = _old_style_run("2026-12-07", "2026-12-13")
        repo.save_raw(_item(a_run))
    with b.use():
        b_run = local_db.create_run("2026-12-09", created_by="b")
        assert b_run.period_start != "2026-12-07"
    _sync(a)
    _sync(b)
    with b.use():
        assert len(local_db.list_runs()) == 1
        shown = local_db.list_runs()[0]
        assert [x.id for x in repo.list_raw(shown.id)] == ["manual:1"]


def test_split_week_is_merged_into_shown_run(fake: FakeRemote, pcs: tuple[Pc, Pc]) -> None:
    """이미 같은 주가 둘로 갈라진 PC: 자료가 드롭다운에 보이는 실행으로 옮겨진다."""
    a, _ = pcs
    with a.use():
        old = _old_style_run("2026-12-07", "2026-12-13")
        repo.save_raw(_item(old))
        (a.root / "b1_reannounce.json").write_text(json.dumps({str(old): ["law:1"]}), "utf-8")
        shown = local_db.create_run("2026-12-09", created_by="a")
        assert repo.list_raw(shown.id) == []
    _sync(a)
    with a.use():
        assert local_db.list_runs()[0].id == shown.id
        assert [x.id for x in repo.list_raw(shown.id)] == ["manual:1"]
        data = json.loads((a.root / "b1_reannounce.json").read_text("utf-8"))
        assert data[str(shown.id)] == ["law:1"]
