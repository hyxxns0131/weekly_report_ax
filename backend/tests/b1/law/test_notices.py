"""식약처 공지 ↔ 법령 (law/notices.py). 가상 데이터만.

12-09: 공지는 법령 묶음에 넣지 않고 원문 항목 카드로 보인다. 법제처 법령에 대조 표시만 단다.
"""

from datetime import UTC, date, datetime

import pytest

from app.b1_select.law import notices
from app.core.schema import Category, Crosscheck, Label, LawChange, RawItem, Selection, Source


def raw(item_id: str, title: str, source: Source = Source.mfds_notice) -> RawItem:
    return RawItem(
        id=item_id,
        run_id=1,
        source=source,
        title=title,
        body="[가상] 본문",
        posted_at=date(2026, 12, 3),
        url="https://example.com/demo",
        collected_at=datetime(2026, 12, 4, tzinfo=UTC),
    )


def sel(item_id: str, label: Label) -> Selection:
    return Selection(
        item_id=item_id,
        ai_label=label,
        ai_category=Category.law_change,
        ai_reason="",
        evidence_quote="",
    )


def test_from_raw_reads_name_and_date_only() -> None:
    law = notices.from_raw(
        raw("mfds_notice:1", "[가상] 「식품첨가물의 기준 및 규격」 일부개정고시")
    )
    assert law.law_name == "식품첨가물의 기준 및 규격"
    assert law.change_type == "일부개정"
    assert law.promulgated_at == date(2026, 12, 3)
    assert law.effective_at is None and law.number is None  # 공지에서 못 읽음 → 확인 필요
    assert notices.is_notice(law) and law.crosscheck == Crosscheck.not_checked  # 불일치로 세지 않음


def test_notice_only_marks_law_api_and_is_not_added() -> None:
    """12-09: 같은 이름 법제처 법령에 '식약처 공지에도 있음'만 달고, 공지는 법령으로 넣지 않는다."""
    api = LawChange(id="law:1", law_name="식품첨가물의 기준 및 규격", kind="행정규칙")
    out = notices.merge(
        [api],
        [
            raw("mfds_notice:1", "「식품첨가물의 기준 및 규격」 일부개정고시"),
            raw("mfds_notice:2", "(알림) 가상 지정 현황"),
        ],
    )
    assert [c.id for c in out] == ["law:1"]
    assert api.crosscheck == Crosscheck.match and api.crosscheck_note == notices.NOTE_BOTH


def test_old_notice_rows_are_hidden_from_law_list(monkeypatch: pytest.MonkeyPatch) -> None:
    """12-08에 법령 묶음으로 저장된 공지 행은 읽을 때 뺀다 (항목 카드로 보인다)."""
    law = LawChange(id="law:1", law_name="가상 고시")
    old_notice = notices.from_raw(raw("mfds_notice:1", "「가상 고시 가」 일부개정"))
    monkeypatch.setattr(notices.repo, "list_law", lambda run_id: [law, old_notice])
    monkeypatch.setattr(notices.local_db, "get_run", lambda run_id: None)
    assert [c.id for c in notices.live_laws(1)] == ["law:1"]


def test_old_rows_outside_rule_are_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    """예전 기준으로 저장된 행은 지금 기준(이번 주 공포·고시)에 안 맞으면 읽을 때 뺀다.
    12-11: 곧 시행(시행일 가까운 지난 개정)도 뺀다."""
    from types import SimpleNamespace

    new = LawChange(id="law:new", promulgated_at=date(2026, 12, 8), effective_at=date(2027, 4, 4))
    soon = LawChange(
        id="law:soon", promulgated_at=date(2026, 6, 1), effective_at=date(2026, 12, 20)
    )
    old = LawChange(id="law:old", promulgated_at=date(2026, 5, 26), effective_at=date(2026, 11, 27))
    notice = notices.from_raw(raw("mfds_notice:9", "「가상 고시」 일부개정"))
    run = SimpleNamespace(period_start="2026-12-05", period_end="2026-12-11")
    monkeypatch.setattr(notices.local_db, "get_run", lambda run_id: run)
    monkeypatch.setattr(notices.repo, "list_law", lambda run_id: [new, soon, old, notice])
    monkeypatch.setattr(notices.repo, "get_selection", lambda i: None)
    monkeypatch.setattr(notices.local_db, "run_for_week", lambda end: None)  # 진짜 DB를 읽지 않게
    assert [c.id for c in notices.live_laws(1)] == ["law:new"]  # 곧 시행·공지 행도 뺀다


def test_deadline_day_law_already_in_last_week_is_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    """12-12 KHW: 지난 마감일(12/4) 법령은 지난주에 이미 받았으면 이번 주가 아니다.
    예전 규칙(월~일, 끝날 12/6)으로 저장된 지난주도 같은 주(금요일)로 찾는다.
    화면엔 없는데 '법령 1건 고객사 확인 전'으로 메일을 막던 것."""
    from types import SimpleNamespace

    old = LawChange(id="law:old", promulgated_at=date(2026, 12, 4))  # 지난주에 받음
    late = LawChange(id="law:late", promulgated_at=date(2026, 12, 4))  # 마감 뒤에 올라옴
    new = LawChange(id="law:new", promulgated_at=date(2026, 12, 8))
    now = SimpleNamespace(id=2, period_start="2026-12-05", period_end="2026-12-11")
    last = SimpleNamespace(id=1, period_start="2026-11-30", period_end="2026-12-06")
    laws = {1: [old], 2: [old, late, new]}
    monkeypatch.setattr(notices.local_db, "get_run", lambda run_id: now)
    monkeypatch.setattr(
        notices.local_db,
        "run_for_week",
        lambda end: last if end == date(2026, 12, 4) else None,
    )
    monkeypatch.setattr(notices.repo, "list_law", lambda run_id: laws[run_id])
    assert [c.id for c in notices.live_laws(2)] == ["law:late", "law:new"]
