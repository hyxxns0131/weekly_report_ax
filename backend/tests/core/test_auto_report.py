"""보고서 자동 생성 (KHS, 12-10). 가상 데이터만 쓴다 (A사·B사, 가상 법령).

실제 수집·AI·Gmail은 부르지 않는다: 기존 기능(b1 수집, b2 조립·초안, Gmail)은 가짜로 바꾼다.
"""

import random
from collections.abc import Iterator
from datetime import date, datetime, timedelta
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


def _law(lid: str, eff: date | None) -> LawChange:
    return LawChange(id=lid, law_name=f"가상 고시 {lid}", effective_at=eff)


def test_rule_pick_prefers_upcoming_then_recent() -> None:
    today = date(2026, 12, 10)
    laws = [
        _law("old", today - timedelta(days=30)),
        _law("recent", today - timedelta(days=3)),
        _law("soon", today + timedelta(days=5)),
        _law("later", today + timedelta(days=40)),
    ]
    assert reannounce_pick.rule_pick(laws, today) == ["soon"]
    assert reannounce_pick.rule_pick(laws[:2], today) == ["recent"]
    assert reannounce_pick.rule_pick([], today) == []


def test_pick_falls_back_to_rule_when_ai_off(monkeypatch: pytest.MonkeyPatch) -> None:
    today = date(2026, 12, 10)
    laws = [_law("a", today - timedelta(days=3)), _law("b", today + timedelta(days=2))]
    monkeypatch.setattr(reannounce_pick, "candidates", lambda *a: laws)
    got = reannounce_pick.pick(1, today)
    assert got.law_ids == ["b"] and got.by_ai is False


def test_ai_pick_keeps_only_known_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    today = date(2026, 12, 10)
    laws = [_law("a", today), _law("b", today)]
    sent: list[str] = []

    def fake(system: str, user: str, version: str, **_: Any) -> dict[str, Any]:
        sent.append(user)
        return {
            "picks": [
                {"law_id": "zzz", "reason": "없는 법령"},
                {"law_id": "b", "reason": "곧 시행"},
                {"law_id": "b", "reason": "중복"},
            ]
        }

    monkeypatch.setattr(reannounce_pick.llm, "call_json", fake)
    monkeypatch.setattr(reannounce_pick, "candidates", lambda *a: laws)
    got = reannounce_pick.pick(1, today)
    assert got.law_ids == ["b"] and got.by_ai and "곧 시행" in got.reason
    assert "A사" not in sent[0]  # 공개 법령 정보만 보낸다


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
    repo.save_report(rid, {"tip": "담당자가 쓴 팁", "reannounce": "담당자가 쓴 재안내"})
    calls: list[str] = []
    _fake_b1_b2(monkeypatch, rid, calls)
    monkeypatch.setattr(b2_input, "load_selection", lambda r, t, source="api": _ws(r))
    monkeypatch.setattr(
        reannounce_pick, "pick", lambda *a: pytest.fail("저장된 재안내가 있으면 고르지 않는다")
    )
    monkeypatch.setattr(
        tip_pick, "pick", lambda *a: pytest.fail("저장된 팁이 있으면 고르지 않는다")
    )
    job = service.Job(steps=[service.Step(id=i, name=n) for i, n in service.STEPS])
    service.run_steps(job, "tok", NOW)
    assert job.state == "done" and calls == ["collect", "report", "drafts"]
    saved = repo.get_report(rid) or {}
    assert saved["tip"] == "담당자가 쓴 팁" and saved["reannounce"] == "담당자가 쓴 재안내"
    states = {s.id: s.state for s in job.steps}
    assert states["reannounce"] == "skipped" and states["tip"] == "skipped"


def test_no_reannounce_when_new_law_this_week(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b2_mail import input as b2_input

    rid = _run("2026-12-10")
    calls: list[str] = []
    _fake_b1_b2(monkeypatch, rid, calls)
    new = LawChange(id="law:1", law_name="가상 고시", effective_at=date(2026, 12, 9))
    monkeypatch.setattr(b2_input, "load_selection", lambda r, t, source="api": _ws(r, [new]))
    monkeypatch.setattr(reannounce_pick, "pick", lambda *a: pytest.fail("새 개정이 있으면 안 고름"))
    job = service.Job(steps=[service.Step(id=i, name=n) for i, n in service.STEPS])
    service.run_steps(job, "tok", NOW)
    step = next(s for s in job.steps if s.id == "reannounce")
    assert step.state == "skipped" and "새 개정 1건" in step.message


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


def test_candidates_use_past_laws_and_skip_this_week(monkeypatch: pytest.MonkeyPatch) -> None:
    rid = _run("2026-12-10")  # 수집 기간 12/5~12/11
    past = LawChange(id="law:past", law_name="가상 고시 갑", promulgated_at=date(2026, 11, 27))
    this_week = LawChange(id="law:now", law_name="가상 고시 을", promulgated_at=date(2026, 12, 8))
    no_date = LawChange(id="law:nodate", law_name="가상 고시 병")
    old = LawChange(id="law:old", law_name="가상 고시 정", promulgated_at=date(2026, 9, 1))
    monkeypatch.setattr(
        reannounce_pick, "_fresh", lambda lo, hi, notes: [past, this_week, no_date, old]
    )
    got = {x.id for x in reannounce_pick.candidates(rid, date(2026, 12, 10))}
    assert got == {"law:past"}


def test_reannounce_text_for_law_not_in_run(monkeypatch: pytest.MonkeyPatch) -> None:
    rid = _run("2026-12-10")
    law = LawChange(
        id="law:past",
        law_name="가상 표시기준",
        change_type="일부개정",
        number="제2026-1호",
        promulgated_at=date(2026, 11, 27),
        effective_at=date(2026, 12, 20),
        ai_summary="가상 요약 문장",
        source_url="https://example.org/law",
    )
    texts = service.reannounce_texts(rid, [law])
    assert len(texts) == 1
    assert "가상 표시기준" in texts[0] and "제2026-1호" in texts[0] and "가상 요약 문장" in texts[0]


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
