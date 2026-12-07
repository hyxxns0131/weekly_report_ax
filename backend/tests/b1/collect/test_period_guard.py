"""B1-01~07 저장 직전 수집 기간 확인 (12-07 KHW 요청). 모든 글은 가상이다.

수집 기간 = 주차의 월~일. 그 밖이면 저장하지 않는다. 검사지시는 기간이 겹치면 넣으므로
게시일로 거르지 않는다. 게시일이 없으면 통과시키고 선별에서 검토 필요로 보낸다.
"""

from datetime import date, datetime

from app.b1_select.collect.base import CollectResult
from app.b1_select.collect.service import keep_in_period
from app.core.schema import RawItem, Source

START, END = date(2026, 11, 30), date(2026, 12, 6)


def _item(n: int, source: Source, posted: date | None) -> RawItem:
    return RawItem(
        id=f"{source.value}:{n}",
        run_id=1,
        source=source,
        title=f"가상 글 {n}",
        body="",
        posted_at=posted,
        collected_at=datetime(2026, 12, 7, 9, 0),
    )


def test_drops_items_outside_week() -> None:
    result = CollectResult(
        source="impfood_unfit",
        status="ok",
        message="3건",
        items=[
            _item(1, Source.impfood_unfit, date(2026, 11, 30)),  # 월: 안
            _item(2, Source.impfood_unfit, date(2026, 12, 6)),  # 일: 안
            _item(3, Source.impfood_unfit, date(2026, 12, 7)),  # 다음 주 월: 밖
        ],
    )
    out = keep_in_period(result, START, END)
    assert [i.id for i in out.items] == ["impfood_unfit:1", "impfood_unfit:2"]
    assert "기간 밖 1건 제외" in out.message


def test_keeps_inspection_and_no_date() -> None:
    result = CollectResult(
        source="x",
        status="ok",
        items=[
            _item(1, Source.impfood_inspection, date(2026, 11, 2)),  # 검사지시: 겹침으로 이미 거름
            _item(2, Source.mfds_notice, None),  # 게시일 없음: 선별에서 검토 필요
        ],
    )
    out = keep_in_period(result, START, END)
    assert len(out.items) == 2
    assert out.message == ""
