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
    assert [c.id for c in notices.live_laws(1)] == ["law:new"]  # 곧 시행·공지 행도 뺀다
