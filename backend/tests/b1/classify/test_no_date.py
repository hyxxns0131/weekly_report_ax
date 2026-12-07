"""B1-08 게시일 없는 자동 수집 자료 → 검토 필요 (12-07 KHW 요청). 모든 글은 가상이다."""

from datetime import date, datetime

from fastapi.testclient import TestClient

from app.b1_select.classify import no_date
from app.b1_select.classify.service import classify_item
from app.core.schema import Label, RawItem, Source
from app.core.storage import local_db, repo

TITLE = "해외제조업소 등록 안내"  # 규칙상 '관련' (test_order_rules)


def test_rule() -> None:
    assert no_date.applies(Label.relevant, "mfds_notice", None)
    assert not no_date.applies(Label.relevant, "mfds_notice", date(2026, 12, 1))
    assert not no_date.applies(Label.irrelevant, "mfds_notice", None)  # 무관은 그대로
    assert not no_date.applies(Label.relevant, "manual", None)  # 담당자가 직접 올린 자료
    assert not no_date.applies(Label.relevant, "gmail_inbox", None)


def _raw(item_id: str, source: Source, posted: date | None) -> RawItem:
    return RawItem(
        id=item_id,
        run_id=1,
        source=source,
        title=TITLE,
        body="",
        posted_at=posted,
        collected_at=datetime(2026, 12, 7, 9, 0),
    )


def test_classify_sends_no_date_to_review(client: TestClient) -> None:
    local_db.create_run("2026-12-07", None)
    repo.save_raw(_raw("mfds_notice:x1", Source.mfds_notice, None))
    repo.save_raw(_raw("mfds_notice:x2", Source.mfds_notice, date(2026, 12, 1)))
    repo.save_raw(_raw("manual:x3", Source.manual, None))

    a = classify_item("mfds_notice:x1", TITLE, "")
    assert a.ai_label == Label.review_needed
    assert no_date.REASON in a.ai_reason
    assert classify_item("mfds_notice:x2", TITLE, "").ai_label == Label.relevant
    assert classify_item("manual:x3", TITLE, "").ai_label == Label.relevant
