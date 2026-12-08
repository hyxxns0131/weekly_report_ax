"""식약처 공지 → 📜 법령 묶음 (12-08 사용자 결정, law/notices.py). 가상 데이터만."""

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


def test_same_name_as_law_api_is_merged() -> None:
    api = LawChange(id="law:1", law_name="식품첨가물의 기준 및 규격", kind="행정규칙")
    out = notices.merge(
        [api],
        [
            raw("mfds_notice:1", "「식품첨가물의 기준 및 규격」 일부개정고시"),
            raw("mfds_notice:2", "「가상 고시」 제정"),
        ],
    )
    assert [c.id for c in out] == ["law:1", "mfds_notice:2"]
    assert api.crosscheck == Crosscheck.match and api.crosscheck_note == notices.NOTE_BOTH


def test_irrelevant_notice_leaves_law_section(monkeypatch: pytest.MonkeyPatch) -> None:
    kept = notices.from_raw(raw("mfds_notice:1", "「가상 고시 가」 일부개정"))
    gone = notices.from_raw(raw("mfds_notice:2", "「가상 고시 나」 일부개정"))
    labels = {"mfds_notice:1": Label.review_needed, "mfds_notice:2": Label.irrelevant}
    monkeypatch.setattr(notices.repo, "list_law", lambda run_id: [kept, gone])
    monkeypatch.setattr(notices.local_db, "get_run", lambda run_id: None)
    monkeypatch.setattr(
        notices.repo, "get_selection", lambda i: sel(i, labels[i]) if i in labels else None
    )
    assert [c.id for c in notices.live_laws(1)] == ["mfds_notice:1"]
    assert notices.in_law_section(raw("mfds_notice:1", "x"))
    assert not notices.in_law_section(raw("mfds_notice:2", "x"))  # 무관 → 항목 카드(✖ 무관)로
    assert not notices.in_law_section(raw("impfood_unfit:1", "x", Source.impfood_unfit))


def test_old_rows_outside_rule_are_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    """예전 기준(시행일 2주 전까지)으로 저장된 행은 지금 기준에 안 맞으면 읽을 때 뺀다 (12-08)."""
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
    assert [c.id for c in notices.live_laws(1)] == ["law:new", "law:soon", "mfds_notice:9"]
