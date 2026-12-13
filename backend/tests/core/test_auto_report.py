"""보고서 자동 생성 (KHS, 12-10). 가상 데이터만 쓴다 (A사·B사, 가상 법령).

실제 수집·AI·Gmail은 부르지 않는다: 기존 기능(b1 수집, b2 조립·초안, Gmail)은 가짜로 바꾼다.
"""

import random
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.auto_report import reannounce_pick, service, tip_pick
from app.core.config import get_settings
from app.core.schema import LawChange, MailDraft, MailKind, MailStatus, WeeklySelection
from app.core.storage import local_db, repo

NOW = datetime(2026, 12, 10, 10, 0)  # 목요일, 마감일(12/11) 전


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("LOCAL_DB_PATH", str(tmp_path / "weekly.db"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LLM_ENABLED", "false")
    get_settings.cache_clear()
    local_db.init_db()
    monkeypatch.setattr(service, "_job", None)
    yield
    get_settings.cache_clear()


def _run(ref: str) -> int:
    return local_db.create_run(ref, created_by="test").id


# ── 오늘의 팁 ──────────────────────────────────────────────


def test_tip_skips_topics_used_in_last_4_weeks() -> None:
    topics = [t.id for t in tip_pick.fixed_topics()]
    assert len(topics) > 4
    ids = [_run(f"2026-11-{d:02d}") for d in (5, 12, 19, 26)]
    for rid, tid in zip(ids, topics[:4], strict=True):
        repo.save_report(rid, {"tip": "가상 팁", "tip_topic": tid})
    now_run = _run("2026-12-03")
    for seed in range(30):
        got = tip_pick.pick(now_run, random.Random(seed))
        assert got is not None and got.id not in topics[:4]


def test_tip_all_used_picks_oldest() -> None:
    topics = [t.id for t in tip_pick.fixed_topics()]
    # 고정 주제가 4개뿐인 경우를 흉내: 앞 4개만 남긴다
    keep = tip_pick.fixed_topics()[:4]
    ids = [_run(f"2026-11-{d:02d}") for d in (5, 12, 19, 26)]
    for rid, tid in zip(ids, topics[:4], strict=True):
        repo.save_report(rid, {"tip": "가상 팁", "tip_topic": tid})
    now_run = _run("2026-12-03")
    import app.core.auto_report.tip_pick as tp

    orig = tp.fixed_topics
    tp.fixed_topics = lambda: keep  # type: ignore[assignment]
    try:
        got = tip_pick.pick(now_run, random.Random(0))
    finally:
        tp.fixed_topics = orig  # type: ignore[assignment]
    assert got is not None and got.id == topics[0]  # 11/5주에 쓴 것이 가장 오래됨


# ── 법령 재안내 ────────────────────────────────────────────


def _cand(lid: str, when: str, eff: str | None = None) -> dict[str, Any]:
    """b1 재안내 후보 한 줄 (reannounce_pick.candidates 모양)."""
    return {
        "law_id": lid,
        "title": f"가상 고시 {lid}",
        "law_name": f"가상 고시 {lid}",
        "effective_at": eff,
        "when": when,
        "last_announced": "2026년 11월 3주차",
        "how": "새 법령",
    }


SOON, DONE, UNDATED = "곧 시행", "이미 시행", "시행일 확인 필요"


def test_pool_is_all_dated_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [_cand("a", SOON, "2026-12-20"), _cand("c", DONE, "2026-11-01")]
    monkeypatch.setattr(reannounce_pick, "candidates", lambda *a: rows)
    assert [r["law_id"] for r in reannounce_pick.pool(1)] == ["a", "c"]  # 담당자가 고르지 않는다


def test_candidates_drop_undated(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b1_select.law import announced, reannounce

    def cand(lid: str, when: str, eff: date | None) -> announced.Candidate:
        none = dict.fromkeys(
            ["change_type", "number", "promulgated_at", "articles", "summary", "ai_summary"]
        )
        item = reannounce.ReannounceItem(
            law_id=lid, title=lid, law_name=lid, effective_at=eff, source_url=None, text="", **none
        )
        return announced.Candidate(item=item, when=when, last_announced="", how="새 법령")

    got = [cand("a", SOON, date(2026, 12, 20)), cand("u", UNDATED, None)]
    monkeypatch.setattr(announced, "candidates", lambda rid: got)
    assert [r["law_id"] for r in reannounce_pick.candidates(1)] == ["a"]


def _fake_customers_for_reannounce(
    monkeypatch: pytest.MonkeyPatch, who: dict[str, list[str]], staff: dict[str, list[str]]
) -> None:
    from app.b1_select.law import customers as law_customers
    from app.b1_select.match import customers as match_customers
    from app.core.auto_report import ai_review

    monkeypatch.setattr(match_customers, "load_customers", lambda: [])
    monkeypatch.setattr(match_customers, "names", lambda: {"C001": "A사", "C002": "B사"})
    monkeypatch.setattr(
        ai_review,
        "_profiles",
        lambda ids: [{"customer_id": c, "keywords": ["영국-위스키"]} for c in ids],
    )
    monkeypatch.setattr(reannounce_pick, "_laws", lambda rid: {k: LawChange(id=k) for k in who})
    monkeypatch.setattr(law_customers, "reannounce_to", lambda rid, law, cs: who[law.id])
    monkeypatch.setattr(
        law_customers, "staff_values", lambda rid, lid: {c: True for c in staff.get(lid, [])}
    )


def test_assign_ai_picks_per_customer_and_keeps_staff(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [_cand("g", SOON, "2026-12-31"), _cand("s", DONE, "2026-11-09")]
    _fake_customers_for_reannounce(
        monkeypatch, {"g": ["C001", "C002"], "s": ["C001"]}, {"s": ["C001"]}
    )
    sent: list[str] = []

    def fake(system: str, user: str, version: str, **_: Any) -> dict[str, Any]:
        sent.append(user)
        cid = "C001" if "C001" in user else "C002"
        if cid == "C001":  # g는 C001에 안 중요, s는 AI가 뺐지만 담당자가 넣은 고객사
            return {"picks": [{"law_id": "zzz", "reason": "없는 법령"}]}
        return {"picks": [{"law_id": "g", "importance": "높음", "reason": "위스키 표시"}]}

    monkeypatch.setattr(reannounce_pick.llm, "call_json", fake)
    got = reannounce_pick.assign(1, rows, "2026-12-11")
    assert got.by_ai
    assert got.keep == {"가상고시g": ["C002"], "가상고시s": ["C001"]}
    assert [r["law_id"] for r in got.rows] == ["g", "s"]  # 담당자용 = 화주들이 받은 법령 전부
    assert all("A사" not in u and "B사" not in u for u in sent)  # 이름은 보내지 않는다


def test_assign_without_ai_keeps_b1_recipients(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [_cand("g", SOON, "2026-12-31"), _cand("n", SOON, "2027-01-01")]
    _fake_customers_for_reannounce(monkeypatch, {"g": ["C001", "C002"], "n": []}, {})
    got = reannounce_pick.assign(1, rows, "2026-12-11")  # LLM_ENABLED=false
    assert not got.by_ai
    assert got.keep == {"가상고시g": ["C001", "C002"], "가상고시n": []}
    # b1이 받는 고객사를 못 정한 법령은 담당자용 요약에만 넣는다 (b1 3단계)
    assert [r["law_id"] for r in got.rows] == ["g", "n"]


def test_assign_keeps_reannounce_when_ai_drops_everything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """새 개정이 없으면 재안내는 꼭 한다 (12/11 HS): 아무도 안 받으면 후보 전부를 담당자용에."""
    rows = [_cand("g", SOON, "2026-12-31"), _cand("s", DONE, "2026-11-09")]
    _fake_customers_for_reannounce(monkeypatch, {"g": ["C001"], "s": ["C002"]}, {})
    monkeypatch.setattr(reannounce_pick.llm, "call_json", lambda *a, **k: {"picks": []})
    got = reannounce_pick.assign(1, rows, "2026-12-11")
    assert [r["law_id"] for r in got.rows] == ["g", "s"]
    assert got.keep == {"가상고시g": [], "가상고시s": []}  # 고객사 메일에는 넣지 않는다


def test_assign_drops_law_ai_removed_from_every_customer(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [_cand("g", SOON, "2026-12-31"), _cand("s", DONE, "2026-11-09")]
    _fake_customers_for_reannounce(monkeypatch, {"g": ["C001"], "s": ["C001"]}, {})
    monkeypatch.setattr(
        reannounce_pick.llm, "call_json", lambda *a, **k: {"picks": [{"law_id": "g"}]}
    )
    got = reannounce_pick.assign(1, rows, "2026-12-11")
    assert [r["law_id"] for r in got.rows] == ["g"]
    assert got.keep == {"가상고시g": ["C001"]}


def test_narrow_only_when_text_is_ours() -> None:
    keep = {reannounce_pick.KEEP: {"가상고시g": ["C002"]}}
    who = {"law:g": ["C001", "C002"], "law:new": ["C001"]}
    names = {"law:g": "가상 고시 g"}
    ours = {**keep, "reannounce": "글", reannounce_pick.TEXT: "글"}
    assert reannounce_pick.narrow(ours, who, names) == {"law:g": ["C002"], "law:new": ["C001"]}
    staff_text = {**keep, "reannounce": "담당자 글", reannounce_pick.TEXT: "글"}
    assert reannounce_pick.narrow(staff_text, who, names) == who


# ── 버튼 1: 순서 ───────────────────────────────────────────


class _Auto:
    def __init__(self, run_id: int) -> None:
        self.ok, self.run_id, self.week_label = True, run_id, "2026년 12월 2주차"
        self.total, self.relevant, self.review_needed = 3, 2, 0
        self.failed_sources: list[str] = []
        self.message = ""


def _fake_b1_b2(monkeypatch: pytest.MonkeyPatch, run_id: int, calls: list[str]) -> None:
    from app.b1_select.collect import auto as b1_auto
    from app.b2_mail.draft import service as draft_service
    from app.b2_mail.report import service as report_service

    monkeypatch.setattr(b1_auto, "run_once", lambda now: calls.append("collect") or _Auto(run_id))
    monkeypatch.setattr(report_service, "build", lambda rid, tok: calls.append("report"))
    monkeypatch.setattr(
        draft_service, "generate", lambda rid, tok: calls.append("drafts") or [1, 2, 3]
    )


def _ws(run_id: int, laws: list[LawChange] | None = None) -> WeeklySelection:
    return WeeklySelection(
        run_id=run_id,
        period_start=date(2026, 12, 5),
        period_end=date(2026, 12, 11),
        week_label="2026년 12월 2주차",
        law_changes=laws or [],
    )


def test_stops_when_review_needed_left(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b2_mail import input as b2_input

    rid = _run("2026-12-10")
    calls: list[str] = []
    _fake_b1_b2(monkeypatch, rid, calls)

    def blocked(run_id: int, token: str | None, source: str = "api") -> WeeklySelection:
        raise b2_input.B1Unavailable("검토 필요 2건이 남아 있어요", status_code=409)

    monkeypatch.setattr(b2_input, "load_selection", blocked)
    job = service.Job(steps=[service.Step(id=i, name=n) for i, n in service.STEPS])
    service.run_steps(job, "tok", NOW)
    assert job.state == "needs_review" and "검토 필요 2건" in job.message
    assert calls == ["collect"]  # 보고서·초안은 만들지 않는다


def test_full_run_keeps_saved_tip_and_reannounce(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b2_mail import input as b2_input

    rid = _run("2026-12-10")
    repo.save_report(
        rid,
        {
            "tip": "담당자가 쓴 팁",
            "reannounce": "담당자가 쓴 재안내",
            "keep_empty_sections": ["inspection", "law", "tip"],  # 12/10 이 탭이 켜 둔 값
        },
    )
    calls: list[str] = []
    _fake_b1_b2(monkeypatch, rid, calls)
    monkeypatch.setattr(b2_input, "load_selection", lambda r, t, source="api": _ws(r))
    monkeypatch.setattr(
        reannounce_pick, "pool", lambda *a: pytest.fail("저장된 재안내가 있으면 고르지 않는다")
    )
    monkeypatch.setattr(
        tip_pick, "pick", lambda *a: pytest.fail("저장된 팁이 있으면 고르지 않는다")
    )
    job = service.Job(steps=[service.Step(id=i, name=n) for i, n in service.STEPS])
    service.run_steps(job, "tok", NOW)
    assert job.state == "done" and calls == ["collect", "report", "drafts"]
    saved = repo.get_report(rid) or {}
    assert saved["tip"] == "담당자가 쓴 팁" and saved["reannounce"] == "담당자가 쓴 재안내"
    assert "keep_empty_sections" not in saved  # 빈 섹션은 메일 탭처럼 뺀다 (12/11)
    states = {s.id: s.state for s in job.steps}
    assert states["reannounce"] == "skipped" and states["tip"] == "skipped"


def test_no_reannounce_when_new_law_this_week(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b2_mail import input as b2_input

    rid = _run("2026-12-10")
    calls: list[str] = []
    _fake_b1_b2(monkeypatch, rid, calls)
    new = LawChange(id="law:1", law_name="가상 고시", effective_at=date(2026, 12, 9))
    monkeypatch.setattr(b2_input, "load_selection", lambda r, t, source="api": _ws(r, [new]))
    monkeypatch.setattr(reannounce_pick, "pool", lambda *a: pytest.fail("새 개정이 있으면 안 고름"))
    job = service.Job(steps=[service.Step(id=i, name=n) for i, n in service.STEPS])
    service.run_steps(job, "tok", NOW)
    step = next(s for s in job.steps if s.id == "reannounce")
    assert step.state == "skipped" and "새 개정 1건" in step.message


def test_new_law_without_customers_does_not_block_reannounce(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """관련 고객사 0곳인 새 법령은 고객사 메일에 안 가니 재안내를 막지 않는다 (12/12 팀원 요청)."""
    from app.b2_mail import input as b2_input

    rid = _run("2026-12-10")
    calls: list[str] = []
    _fake_b1_b2(monkeypatch, rid, calls)
    new = LawChange(id="law:1", law_name="가상 고시", effective_at=date(2026, 12, 9))
    monkeypatch.setattr(b2_input, "load_selection", lambda r, t, source="api": _ws(r, [new]))
    monkeypatch.setattr(b2_input, "load_law_customers", lambda r, t, source="api": {"law:1": []})
    picked: list[int] = []
    monkeypatch.setattr(reannounce_pick, "pool", lambda *a: picked.append(1) or [])
    job = service.Job(steps=[service.Step(id=i, name=n) for i, n in service.STEPS])
    service.run_steps(job, "tok", NOW)
    step = next(s for s in job.steps if s.id == "reannounce")
    assert "새 개정" not in step.message


# ── 버튼 2: 승인 + Gmail 초안함 ─────────────────────────────


def _draft(rid: int, cid: str | None, warnings: list[str]) -> MailDraft:
    kind = MailKind.customer if cid else MailKind.staff_summary
    return repo.upsert_draft(
        MailDraft(
            id=0,
            run_id=rid,
            kind=kind,
            customer_id=cid,
            subject="가상",
            ai_body="본문",
            warnings=warnings,
        )
    )


def test_to_gmail_approves_clean_and_skips_warned(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b2_mail.draft.checks import OTHER_CUSTOMER
    from app.b2_mail.send import gmail_draft

    rid = _run("2026-12-10")
    clean = _draft(rid, "C001", [])
    warned = _draft(rid, "C002", [f"{OTHER_CUSTOMER}: B사"])
    saved: list[int] = []
    got_names: list[dict[str, str] | None] = []

    def fake_save(d: Any, **kw: Any) -> str:
        saved.append(d.id)
        got_names.append(kw.get("names"))
        return f"g{d.id}"

    monkeypatch.setattr(gmail_draft, "customer_names", lambda token: {"C001": "A사", "C002": "B사"})
    monkeypatch.setattr(gmail_draft, "save_to_gmail", fake_save)
    monkeypatch.setattr(gmail_draft, "send_gmail_draft", lambda *_: pytest.fail("발송하지 않는다"))
    out = service.to_gmail(rid, "담당자1")
    assert (out.saved, out.skipped, out.failed) == (1, 1, 0)
    assert saved == [clean.id]
    assert got_names == [{"C001": "A사", "C002": "B사"}]  # 제목에 화주 이름을 붙이게 넘긴다
    got = repo.get_draft(clean.id)
    assert got is not None and got.status == MailStatus.approved
    assert got.approved_by == "담당자1" and got.gmail_draft_id == f"g{clean.id}"
    other = repo.get_draft(warned.id)
    assert other is not None and other.status == MailStatus.draft and other.gmail_draft_id is None


def test_approve_all_approves_with_warnings_but_not_other_customer() -> None:
    from app.b2_mail.draft.checks import OTHER_CUSTOMER

    rid = _run("2026-12-10")
    staff = _draft(rid, None, ["'확인 필요' 남음 1줄"])
    clean = _draft(rid, "C001", [])
    leak = _draft(rid, "C002", [f"{OTHER_CUSTOMER}: B사"])
    assert service.approve_all(rid, "담당자1") == (2, 1)
    for d in (staff, clean):
        got = repo.get_draft(d.id)
        assert got is not None and got.status == MailStatus.approved
        assert got.approved_by == "담당자1"
    other = repo.get_draft(leak.id)
    assert other is not None and other.status == MailStatus.draft
    assert service.approve_all(rid, "담당자1") == (0, 1)  # 이미 승인한 것은 다시 안 함


def test_to_gmail_puts_checked_warnings_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """12/10 HS: '확인 필요'·원문에 없는 숫자 경고는 승인하며 넣고, 경고는 결과에 보여 준다."""
    from app.b2_mail.send import gmail_draft

    rid = _run("2026-12-10")
    warned = _draft(rid, None, ["원문에 없는 숫자: 2027"])
    monkeypatch.setattr(gmail_draft, "save_to_gmail", lambda d, **_: f"g{d.id}")
    monkeypatch.setattr(gmail_draft, "send_gmail_draft", lambda *_: pytest.fail("발송하지 않는다"))
    out = service.to_gmail(rid, "담당자1")
    assert (out.saved, out.skipped) == (1, 0)
    assert (
        out.items[0].warnings == ["원문에 없는 숫자: 2027"] and "경고 1개" in out.items[0].message
    )
    got = repo.get_draft(warned.id)
    assert got is not None and got.status == MailStatus.approved and got.gmail_draft_id


def test_to_gmail_refuses_closed_week() -> None:
    rid = _run("2026-12-10")
    local_db.close_run(rid, "test")
    with pytest.raises(service.Closed):
        service.to_gmail(rid, "담당자1")


# ── API ────────────────────────────────────────────────────


def test_api_needs_login_and_reports_status(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    assert client.get("/api/core/auto-report/status").status_code == 401
    res = client.get("/api/core/auto-report/status", headers=auth_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["job"]["state"] in ("idle", "done", "failed", "needs_review")
    assert body["closed"] is False


def test_api_run_refused_when_week_closed(client: TestClient, auth_headers: dict[str, str]) -> None:
    run = local_db.open_current_run(local_db.now_kst().date(), "test")
    local_db.close_run(run.id, "test")
    res = client.post("/api/core/auto-report/run", headers=auth_headers)
    assert res.status_code == 409


# ── 2차 (12-10): 재안내 후보 넓히기 · 빈 섹션 남기기 ──────────


def test_reannounce_text_from_candidate() -> None:
    rid = _run("2026-12-10")
    row = {
        **_cand("law:past", SOON, "2026-12-20"),
        "law_name": "가상 표시기준",
        "change_type": "일부개정",
        "number": "제2026-1호",
        "promulgated_at": "2026-11-27",
        "ai_summary": "가상 요약 문장",
        "source_url": "https://example.org/law",
    }
    texts = service.reannounce_texts(rid, [row])
    assert len(texts) == 1
    assert "「가상 표시기준」" in texts[0] and "제2026-1호" in texts[0]
    assert "가상 요약 문장" in texts[0]


def test_make_reannounce_uses_ai_rows_and_redo_replaces_staff_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rid = _run("2026-12-10")
    rows = [_cand("a", SOON, "2026-12-20"), _cand("c", DONE, "2026-11-01")]
    monkeypatch.setattr(reannounce_pick, "candidates", lambda *a: rows)
    monkeypatch.setattr(
        reannounce_pick,
        "assign",
        lambda rid, rs, today: reannounce_pick.Assign(
            rows=[rs[1]], keep={"가상고시c": ["C001"]}, customers=[], by_ai=True, reason="테스트"
        ),
    )
    repo.save_report(rid, {"reannounce": "담당자가 메일 탭에서 쓴 글"})
    view = service.reannounce_view(rid)
    assert view.staff_text and all(not i.customers for i in view.items)
    view = service.redo_reannounce(rid, "2026-12-11")
    text = (repo.get_report(rid) or {})["reannounce"]
    assert "「가상 고시 c」" in text and "가상 고시 a" not in text
    assert not view.staff_text and view.items[1].customers == ["C001"]


def test_law_sent_rows_only_for_customers_that_got_mail(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.storage import law_sent

    monkeypatch.setattr(law_sent, "_key", lambda: None)

    laws = {
        "law:1": ("가상 고시 갑", date(2026, 12, 20), "new"),
        "law:2": ("가상 고시 을", None, "reannounce"),
        "law:3": (None, None, "new"),  # 이름 없으면 뺀다
    }
    who = {"law:1": ["C001", "C002"], "law:2": ["C002"], "law:3": ["C001"], "law:9": ["C001"]}
    rows = law_sent.rows_for(5, "2026년 12월 2주차", laws, who, {"C002"})
    got = {(r["law_key"], r["customer_id"], r["kind"]) for r in rows}
    assert got == {("가상고시갑", "C002", "new"), ("가상고시을", "C002", "reannounce")}
    assert all("A사" not in str(r) for r in rows)
    assert law_sent.record([]) == ""
    assert "건너뜀" in law_sent.record(rows)  # 키가 없는 PC


def test_compose_keeps_empty_sections_only_when_asked() -> None:
    from app.b2_mail.report import service as report_service

    cfg = report_service.config()
    bodies = {"unfit": "   부적합 본문", "inspection": "", "law": "", "tip": "   팁"}
    order = ["unfit", "inspection", "law", "tip"]
    plain = report_service.compose(bodies, order, cfg)
    assert "통관단계" not in plain and plain.count("\n\n") == 1
    kept = report_service.compose(bodies, order, {**cfg, "keep_empty": ["inspection", "law"]})
    assert "2. 통관단계 검사지시 안내" in kept and "4. 주간 검역 정보 안내" in kept
    assert cfg["empty_sections"]["law"] in kept


def test_keep_empty_respects_dropped_sections() -> None:
    from app.b2_mail.report import service as report_service

    saved = {"keep_empty_sections": ["inspection", "law", "tip"]}
    assert report_service.keep_empty(saved, ["law"]) == ["inspection", "tip"]
    assert report_service.keep_empty({}, []) == []


# ── 3차 (12-10): 검토 필요를 AI가 정하기 ─────────────────────


def _item(rid: int, iid: str, label: str, reason: str, final: str | None = None) -> None:
    from app.core.schema import Category, Label, RawItem, Selection, Source

    repo.save_raw(
        RawItem(
            id=iid,
            run_id=rid,
            source=Source.impfood_unfit,
            title=f"가상 부적합 {iid}",
            body="가상 본문 A사 언급",
            collected_at=datetime(2026, 12, 10, 9, 0),
        )
    )
    repo.save_selection(
        Selection(
            item_id=iid,
            ai_label=Label(label),
            final_label=Label(final) if final else None,
            ai_category=Category.unfit,
            ai_reason=reason,
        )
    )


def _fake_customers(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b1_select.match import customers as mc

    people = [
        mc.Customer(
            customer_id="C001",
            display_name="A사",
            keywords=[mc.Keyword(origin_country="영국", food_type="위스키")],
        ),
        mc.Customer(customer_id="C002", display_name="B사"),
    ]
    monkeypatch.setattr(mc, "load_customers", lambda: people)
    monkeypatch.setattr(mc, "names", lambda: {"C001": "A사", "C002": "B사"})
    monkeypatch.setattr(mc, "known", lambda ms: ms)


def test_ai_review_decides_review_needed_without_touching_final(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.auto_report import ai_review
    from app.core.schema import Confidence, CustomerMatch, Label, MatchRule

    _fake_customers(monkeypatch)
    rid = _run("2026-12-10")
    _item(rid, "u:1", "review_needed", "수집 규칙: 애매")  # 후보 없음
    _item(rid, "u:2", "review_needed", "규칙 · 고객사 판단: 검토 필요 후보 1곳")  # △ 후보
    _item(rid, "u:3", "review_needed", "규칙", final="irrelevant")  # 담당자가 정함
    repo.save_match(
        CustomerMatch(
            item_id="u:2",
            customer_id="C001",
            ai_matched=True,
            rule=MatchRule.food_type_parent,
            confidence=Confidence.medium,
            reason="상위 분류 일치",
        )
    )
    sent: list[str] = []

    def fake(system: str, user: str, version: str, **_: Any) -> dict[str, Any]:
        sent.append(user)
        if "u:2" in user or "가상 부적합 u:2" in user:
            return {
                "label": "relevant",
                "reason": "영국 위스키",
                "customers": [
                    {"customer_id": "C001", "related": True, "reason": "같은 원산지·유형"}
                ],
            }
        return {"label": "irrelevant", "reason": "수입식품과 무관"}

    monkeypatch.setattr(ai_review.llm, "call_json", fake)
    res = ai_review.review(rid)
    assert res.decided == 2 and res.failed == 0
    s1 = repo.get_selection("u:1")
    assert s1 is not None and s1.ai_label == Label.irrelevant and s1.final_label is None
    s2 = repo.get_selection("u:2")
    assert s2 is not None and s2.ai_label == Label.relevant
    m = repo.list_matches_for_item("u:2")[0]
    assert m.ai_matched and m.confidence == Confidence.high and m.final_matched is None
    s3 = repo.get_selection("u:3")
    assert s3 is not None and s3.final_label == Label.irrelevant  # 담당자 값 그대로
    assert len(sent) == 2 and all("A사" not in u for u in sent)  # 고객사 이름은 가린다


def test_ai_review_decides_left_candidates_on_human_labeled_item(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """담당자가 관련으로 정한 항목에 △ 고객사가 남으면 그 △만 AI가 정한다 (12-13)."""
    from app.b1_select.classify.by_customer import pending
    from app.core.auto_report import ai_review
    from app.core.schema import Confidence, CustomerMatch, Label, MatchRule

    _fake_customers(monkeypatch)
    rid = _run("2026-12-10")
    _item(rid, "u:9", "relevant", "규칙", final="relevant")
    repo.save_match(
        CustomerMatch(
            item_id="u:9",
            customer_id="C001",
            ai_matched=True,
            final_matched=True,
            rule=MatchRule.food_type_parent,
            confidence=Confidence.high,
            reason="담당자가 추가",
        )
    )
    repo.save_match(
        CustomerMatch(
            item_id="u:9",
            customer_id="C002",
            ai_matched=True,
            rule=MatchRule.food_type_parent,
            confidence=Confidence.medium,
            reason="상위 분류 일치",
        )
    )
    monkeypatch.setattr(
        ai_review.llm,
        "call_json",
        lambda *a, **k: {
            "label": "irrelevant",
            "reason": "x",
            "customers": [{"customer_id": "C002", "related": False, "reason": "다른 재질"}],
        },
    )
    res = ai_review.review(rid)
    assert res.decided == 1 and res.failed == 0
    s = repo.get_selection("u:9")
    assert s is not None and s.final_label == Label.relevant  # 담당자 라벨 그대로
    ms = {m.customer_id: m for m in repo.list_matches_for_item("u:9")}
    assert ms["C001"].final_matched is True  # 담당자 값 그대로
    assert ms["C002"].ai_matched is False and ms["C002"].final_matched is None
    assert not pending(list(ms.values()))


def test_ai_review_leaves_review_needed_when_ai_off(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.auto_report import ai_review
    from app.core.schema import Label

    _fake_customers(monkeypatch)
    rid = _run("2026-12-10")
    _item(rid, "u:9", "review_needed", "수집 규칙: 애매")
    res = ai_review.review(rid)  # LLM_ENABLED=false
    assert res.decided == 0 and res.failed == 1
    s = repo.get_selection("u:9")
    assert s is not None and s.ai_label == Label.review_needed


def test_fallback_decides_what_ai_left(monkeypatch: pytest.MonkeyPatch) -> None:
    """자동 생성 탭은 멈추지 않는다 (12-13 HS): AI가 못 정한 항목은 관련으로 두고 넘어간다."""
    from app.b1_select.result import review_left
    from app.core.auto_report import ai_review
    from app.core.schema import Label

    _fake_customers(monkeypatch)
    rid = _run("2026-12-10")
    _item(rid, "u:9", "review_needed", "수집 규칙: 애매")
    _item(rid, "u:8", "review_needed", "규칙", final="irrelevant")  # 담당자가 정함
    res = ai_review.review(rid)  # LLM_ENABLED=false → 못 정함
    assert res.failed == 1 and review_left(rid) == 1
    fb = ai_review.fallback(rid)
    assert fb.items == 1 and "관련으로 두고" in fb.message
    s = repo.get_selection("u:9")
    assert s is not None and s.ai_label == Label.relevant and s.final_label is None
    assert ai_review.AI_MARK in s.ai_reason  # b1 다시 판단에도 남게
    s8 = repo.get_selection("u:8")
    assert s8 is not None and s8.final_label == Label.irrelevant  # 담당자 값 그대로
    assert review_left(rid) == 0


def _law_setup(monkeypatch: pytest.MonkeyPatch) -> tuple[int, Any]:
    from app.b1_select.law import customers as law_customers
    from app.b1_select.match import customers as mc

    _fake_customers(monkeypatch)
    monkeypatch.setattr(law_customers, "load_customers", mc.load_customers)
    rid = _run("2026-12-10")
    run = local_db.get_run(rid)
    assert run is not None
    law = LawChange(
        id="law:g1",
        law_name="가상 증류주 표시 고시",
        promulgated_at=date.fromisoformat(run.period_end[:10]),
        ai_summary="위스키 등 증류주의 표시 기준을 바꾼다.",
    )
    repo.save_law(rid, law)
    return rid, law


def test_ai_review_decides_law_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    """법령 △ 고객사도 AI가 정한다 (12-12 팀원 요청). 정하면 자동 생성이 멈추지 않는다."""
    from app.b1_select.law import customers as law_customers
    from app.b1_select.result import laws_unconfirmed
    from app.core.auto_report import ai_review
    from app.core.schema import Confidence, Label

    rid, law = _law_setup(monkeypatch)
    people = law_customers.load_customers()
    before = law_customers.matches(rid, law, people)
    assert any(m.confidence == Confidence.medium for m in before)
    assert laws_unconfirmed(rid) == 1
    sent: list[str] = []

    def fake(system: str, user: str, version: str, **_: Any) -> dict[str, Any]:
        sent.append(version)
        assert "A사" not in user  # 고객사 이름은 가린다
        return {"customers": [{"customer_id": "C001", "related": True, "reason": "위스키 수입"}]}

    monkeypatch.setattr(ai_review.llm, "call_json", fake)
    res = ai_review.review(rid)
    assert sent == [ai_review.LAW_PROMPT_VERSION] and res.laws == 1 and res.failed == 0
    assert laws_unconfirmed(rid) == 0
    assert law_customers.state(rid, law, people) == Label.relevant
    m = next(x for x in law_customers.matches(rid, law, people) if x.customer_id == "C001")
    assert m.ai_matched and m.confidence == Confidence.high and m.final_matched is None
    assert "AI 판단" in m.reason
    assert law_customers.for_mail(rid)["law:g1"] == ["C001"]

    # 담당자 [제외]가 AI 값보다 우선
    law_customers.set_staff(rid, "law:g1", ["C001"], False)
    assert law_customers.for_mail(rid)["law:g1"] == []


def test_ai_review_stops_on_law_with_unclear_targets(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b1_select.law import targets
    from app.core.auto_report import ai_review

    rid, law = _law_setup(monkeypatch)
    monkeypatch.setattr(
        targets, "get", lambda law_id: targets.LawTarget(law_id=law_id, unclear=True)
    )
    monkeypatch.setattr(
        ai_review.llm,
        "call_json",
        lambda *a, **k: {"customers": [{"customer_id": "C001", "related": True}]},
    )
    res = ai_review.review(rid)
    assert res.failed == 1 and res.unclear_laws == ["가상 증류주 표시 고시"]
    assert "대상 제품 확인 필요" in res.message


def test_fallback_passes_law_with_unclear_targets(monkeypatch: pytest.MonkeyPatch) -> None:
    """대상 제품 '확인 필요' 법령도 멈추지 않고 '확인 필요' 문구로 메일에 넘긴다 (12-13 HS)."""
    from app.b1_select.law import customers as law_customers
    from app.b1_select.law import targets
    from app.b1_select.result import laws_unconfirmed
    from app.core.auto_report import ai_review

    rid, law = _law_setup(monkeypatch)
    real_get = targets.get

    def get(law_id: str) -> targets.LawTarget:
        t = real_get(law_id)
        if t.source != "staff":
            t.unclear = True
        return t

    monkeypatch.setattr(targets, "get", get)
    ai_review.review(rid)  # AI 꺼짐
    assert laws_unconfirmed(rid) == 1
    fb = ai_review.fallback(rid)
    assert fb.laws == 1 and fb.customers >= 1
    assert laws_unconfirmed(rid) == 0
    t = targets.get(law.id)
    assert t.products == ai_review.FALLBACK_TARGET and t.edited_by == ai_review.FALLBACK_BY
    assert law_customers.for_mail(rid)["law:g1"] == ["C001"]


# ── AI가 경고 정리하기 (12/10 HS: 바로 보낼 수 있는 상태로) ─────────────

LAW_BLOCK = [
    "   # [「가상표시기준」 일부개정 (2026-79 · 시행 2026.12.04.)](https://law.test/1)",
    "   1. 대상 제품: 확인 필요",
    "   2. 조건: 확인 필요",
    "   ==# 요약 : 당류 및 식용유지류의 시행일을 2027년에서 2026년으로 앞당김==",
    "   관련화주: 확인 필요 (수집·선별 법령 카드에서 관련 고객사를 확인해 주세요)",
]
TIP = [
    "   가상 팁 제목",
    "   근거: 「가상법」 관련 조항 (조항 확인 필요) · 최신본 확인 필요",
    "   출처: 국가법령정보센터 https://law.test/2",
]


def test_polish_removes_basis_line_without_ai() -> None:
    from app.core.auto_report import ai_polish

    body, filled, removed = ai_polish.fix_body("\n".join(TIP), "", {}, True, use_ai=False)
    assert "근거:" not in body and "출처: 국가법령정보센터" in body
    assert (filled, removed) == (0, 1)


def test_polish_fills_from_source_and_masks(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import llm
    from app.core.auto_report import ai_polish

    sent: list[str] = []

    def fake(system: str, user: str, version: str, **_: Any) -> Any:
        sent.append(user)
        return {
            "lines": [
                {"n": 1, "text": "1. 대상 제품: 당류 및 식용유지류"},
                {"n": 2, "text": "2. 조건: 시행일을 2030년으로"},  # 원문에 없는 숫자 → 지움
                {"n": 4, "text": None, "customers": ["C002", "C999"]},
            ]
        }

    monkeypatch.setattr(llm, "call_json", fake)
    monkeypatch.setattr(ai_polish, "_profiles", lambda: [{"customer_id": "C002"}])
    names = {"C001": "A사", "C002": "B사"}
    body, filled, removed = ai_polish.fix_body(
        "\n".join([*LAW_BLOCK, "A사 담당자께"]), "", names, True, use_ai=True
    )
    lines = body.splitlines()
    assert lines[1] == "   1. 대상 제품: 당류 및 식용유지류"
    assert not any("2. 조건" in ln for ln in lines)  # 지어낸 숫자가 든 줄은 지운다
    assert "   관련화주: B사" in lines  # 가명 ID → 이 PC에서 이름으로
    assert "확인 필요" not in body
    assert (filled, removed) == (2, 1)
    assert sent and "A사" not in sent[0] and "B사" not in sent[0]  # AI에게 이름은 안 간다


def test_polish_keeps_table_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    """12/12 KHW: 표 칸의 '확인 필요'를 채우라 했더니 AI가 제목+표를 통째로 돌려줘
    표가 두 번 보였음. 한 줄 자리에는 칸 수가 같은 표 줄만 넣고, 아니면 그대로 둔다(지우지 않음)."""
    from app.core import llm
    from app.core.auto_report import ai_polish

    block = [
        "   # 가상 검사강화",
        "     2) 검사 대상 및 항목",
        "     | 원산지 | 대상식품 | 검사항목 |",
        "     |---|---|---|",
        "     | 일본 | 카레 | 확인 필요 |",
    ]

    def whole_table(system: str, user: str, version: str, **_: Any) -> Any:
        return {"lines": [{"n": 4, "text": "2) 검사 대상 및 항목\n| a | b | c |\n|---|---|---|"}]}

    monkeypatch.setattr(llm, "call_json", whole_table)
    body, filled, removed = ai_polish.fix_body("\n".join(block), "", {}, True, use_ai=True)
    assert body.splitlines() == block and (filled, removed) == (0, 0)
    assert body.count("검사 대상 및 항목") == 1

    def row(system: str, user: str, version: str, **_: Any) -> Any:
        return {"lines": [{"n": 4, "text": "| 일본 | 카레 | 정밀검사 |"}]}

    monkeypatch.setattr(llm, "call_json", row)
    body, filled, removed = ai_polish.fix_body("\n".join(block), "", {}, True, use_ai=True)
    assert body.splitlines()[4] == "     | 일본 | 카레 | 정밀검사 |" and filled == 1


def test_polish_leaves_lines_when_ai_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import llm
    from app.core.auto_report import ai_polish

    def boom(*_: Any, **__: Any) -> Any:
        raise llm.AiError("가상 실패")

    monkeypatch.setattr(llm, "call_json", boom)
    monkeypatch.setattr(ai_polish, "_profiles", lambda: [])
    src = "\n".join(LAW_BLOCK)
    body, filled, removed = ai_polish.fix_body(src, "", {}, True, use_ai=True)
    assert body == src and (filled, removed) == (0, 0)


def test_polish_drafts_keeps_staff_body_and_rechecks_numbers() -> None:
    from app.core.auto_report import ai_polish

    rid = _run("2026-12-10")
    repo.save_report(rid, {"reannounce": "가상 법령 2026-79 시행 2027년"})
    ai = repo.upsert_draft(
        MailDraft(
            id=0,
            run_id=rid,
            kind=MailKind.staff_summary,
            subject="가상",
            ai_body="\n".join([*TIP, "   재안내: 2026-79 · 2027년"]),
            warnings=["원문에 없는 숫자: 2026, 2027, 79", "'확인 필요' 남음 1줄"],
        )
    )
    staff = repo.upsert_draft(
        MailDraft(
            id=0,
            run_id=rid,
            kind=MailKind.customer,
            customer_id="C001",
            subject="가상",
            ai_body="\n".join(TIP),
            warnings=["'확인 필요' 남음 1줄"],
        )
    )
    repo.update_draft(staff.id, final_body="담당자가 고친 글 (확인 필요)")
    res = ai_polish.polish(rid, None, "sample")
    got = repo.get_draft(ai.id)
    assert got is not None and got.warnings == [] and "근거:" not in got.ai_body
    kept = repo.get_draft(staff.id)
    assert kept is not None and kept.final_body == "담당자가 고친 글 (확인 필요)"
    assert kept.ai_body == "\n".join(TIP)  # 담당자가 고친 초안은 건드리지 않는다
    assert res.drafts == 1 and res.left == 0


def test_mail_tab_make_drafts_runs_same_polish(monkeypatch: pytest.MonkeyPatch) -> None:
    """보고서·메일 탭 [메일 만들기]도 자동 생성 탭과 같은 AI 정리를 거친다 (12/11 HS)."""
    from app.b2_mail.draft import router as draft_router
    from app.core.auto_report import ai_polish

    rid = _run("2026-12-10")
    d = _draft(rid, "C001", [])
    called: list[tuple[int, str]] = []
    monkeypatch.setattr(draft_router.service, "generate", lambda r, t, s: [d])
    monkeypatch.setattr(ai_polish, "polish", lambda r, t, s="api": called.append((r, s)))
    got = draft_router.make_drafts(rid, "tok", "api")
    assert called == [(rid, "api")] and [x.id for x in got] == [d.id]

    def boom(*a: Any) -> None:
        raise RuntimeError("AI 오류")

    monkeypatch.setattr(ai_polish, "polish", boom)
    assert [x.id for x in draft_router.make_drafts(rid, "tok", "api")] == [d.id]  # 실패해도 초안


def test_freshness_stale_after_selection_or_report_change(monkeypatch: pytest.MonkeyPatch) -> None:
    """메일을 만든 뒤 자료(b1 결과·재안내·팁)가 바뀌면 '다시 만들기'를 띄운다 (12/11)."""
    from app.b2_mail import input as b2_input
    from app.core.auto_report import freshness

    rid = _run("2026-12-10")
    assert not freshness.check(rid, "tok").has_drafts
    _draft(rid, "C001", [])
    ws = _ws(rid)
    monkeypatch.setattr(b2_input, "load_selection", lambda r, t, s="api": ws)
    assert freshness.check(rid, "tok").stale  # 지문 없는 옛 메일은 다시 만들게 한다
    freshness.remember(rid, ws)
    assert not freshness.check(rid, "tok").stale
    saved = repo.get_report(rid) or {}
    repo.save_report(rid, {**saved, "tip": "담당자가 바꾼 팁"})
    assert freshness.check(rid, "tok").stale
    freshness.remember(rid, ws)
    law = LawChange(id="law:9", law_name="가상 고시")
    monkeypatch.setattr(b2_input, "load_selection", lambda r, t, s="api": _ws(r, [law]))
    assert freshness.check(rid, "tok").stale


def test_mail_only_skips_collect(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b1_select.collect import auto as b1_auto
    from app.b2_mail import input as b2_input

    rid = _run("2026-12-10")
    calls: list[str] = []
    _fake_b1_b2(monkeypatch, rid, calls)
    monkeypatch.setattr(b1_auto, "run_once", lambda now: pytest.fail("다시 만들기는 수집 안 함"))
    monkeypatch.setattr(b2_input, "load_selection", lambda r, t, source="api": _ws(r))
    monkeypatch.setattr(tip_pick, "pick", lambda *a: None)
    job = service.Job(steps=[service.Step(id=i, name=n) for i, n in service.STEPS], run_id=rid)
    service.run_steps(job, "tok", NOW, mail_only=True)
    assert job.state == "done" and calls == ["report", "drafts"]
    assert next(s for s in job.steps if s.id == "collect").state == "skipped"


def _two_customers(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b1_select.match import customers as match_customers

    cs = [
        match_customers.Customer(customer_id=c, display_name=n)
        for c, n in (("C001", "A사"), ("C002", "B사"))
    ]
    monkeypatch.setattr(match_customers, "load_customers", lambda: cs)


def test_assign_ai_picks_from_all_customers_when_b1_has_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """b1이 받는 고객사를 못 정하면 전체 고객사를 후보로 AI가 화주 키워드로 고른다 (12/11 HS)."""
    rows = [_cand("g", SOON, "2026-12-31")]
    _fake_customers_for_reannounce(monkeypatch, {"g": []}, {})
    _two_customers(monkeypatch)

    def fake(system: str, user: str, version: str, **_: Any) -> dict[str, Any]:
        return {"picks": [{"law_id": "g"}]} if "C002" in user else {"picks": []}

    monkeypatch.setattr(reannounce_pick.llm, "call_json", fake)
    got = reannounce_pick.assign(1, rows, "2026-12-11")
    assert got.by_ai
    assert got.keep == {"가상고시g": ["C002"]}


def test_assign_all_customers_law_goes_to_staff_only_without_ai(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = [_cand("g", SOON, "2026-12-31")]
    _fake_customers_for_reannounce(monkeypatch, {"g": []}, {})
    _two_customers(monkeypatch)
    got = reannounce_pick.assign(1, rows, "2026-12-11")  # LLM_ENABLED=false
    assert [r["law_id"] for r in got.rows] == ["g"]
    assert got.keep == {"가상고시g": []}  # 모든 고객사에 보내지 않는다


def test_law_sent_received_reads_team_records_from_earlier_weeks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """팀이 같이 보는 law_sent 기록에서 '예전에 받은 고객사'를 읽는다 (12/11 HS)."""
    from app.core.storage import law_sent

    rows = [
        {
            "week_label": "2026년 11월 4주차",
            "law_key": "가상고시",
            "law_id": "x",
            "customer_id": "C001",
        },
        {
            "week_label": "2026년 12월 2주차",
            "law_key": "가상고시",
            "law_id": "x",
            "customer_id": "C002",
        },
        {
            "week_label": "2026년 12월 1주차",
            "law_key": "다른고시",
            "law_id": "y",
            "customer_id": "C003",
        },
        {
            "week_label": "2026년 10월 1주차",
            "law_key": "옛이름",
            "law_id": "law:9",
            "customer_id": "C004",
        },
    ]
    law_sent.clear_cache()
    monkeypatch.setattr(law_sent, "read", lambda law_name=None: rows)
    # 같은 주(12월 2주차) 기록은 빼고 앞 주만, 법령명(공백 무시) 또는 법령 id로 맞춘다
    assert law_sent.received("가상 고시", "law:9", "2026년 12월 2주차") == {"C001", "C004"}
    assert law_sent.received("가상 고시", None, "주차 모름") == set()
    law_sent.clear_cache()


def test_sent_before_adds_team_records(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b1_select.law import customers as law_customers
    from app.core.storage import law_sent

    rid = _run("2026-12-10")
    monkeypatch.setattr(
        law_sent, "received", lambda name, lid, week: {"C007"} if name == "가상 고시" else set()
    )
    law = LawChange(id="law:1", law_name="가상 고시")
    assert law_customers.sent_before(rid, law) == {"C007"}
