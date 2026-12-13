"""마감한 주차는 그대로 둔다 (12-10 사용자 결정).

마감 = 그 주 메일을 다 예약했다는 기록(core runs, KHW). 마감한 주를 열어 보기만 해도 지금 키워드로
다시 판단하면 "그 주에 누구한테 보냈는지" 기록이 바뀐다. 그래서 마감한 주는
- 수집·업로드·분석·다시 판단·관련/무관·추출 칸·법령 값 바꾸기를 하지 않는다(409).
  고치려면 이번 주 현황에서 [마감 풀기]를 먼저 한다.
- 지운 고객사의 판단도 숨기지 않는다. 고객사 번호(M003 등)는 다시 쓰지 않으므로(match/customers.py)
  옛 주의 번호는 늘 같은 회사다. 화면에는 "삭제된 고객사(M003)"로 보인다.
"""

from fastapi import HTTPException

from app.core.schema import CustomerMatch
from app.core.storage import local_db, repo

CLOSED = "마감한 주차라 바꿀 수 없습니다. 이번 주 현황에서 [마감 풀기]를 한 뒤 고쳐 주세요."


def is_closed(run_id: int) -> bool:
    run = local_db.get_run(run_id)
    return bool(run and run.closed_at)


def stop_if_closed(run_id: int) -> None:
    if is_closed(run_id):
        raise HTTPException(status_code=409, detail=CLOSED)


def stop_if_item_closed(item_id: str) -> None:
    """원문 항목이 든 주차가 마감됐으면 409."""
    raw = repo.get_raw(item_id)
    if raw is not None:
        stop_if_closed(raw.run_id)


def kept[CM: CustomerMatch](run_id: int, matches: list[CM]) -> list[CM]:
    """보여 줄 판단: 열린 주는 지금 있는 고객사만(known), 마감한 주는 그때 그대로."""
    from app.b1_select.match.customers import known  # 순환 import 피하기

    return matches if is_closed(run_id) else known(matches)


def deleted_name(customer_id: str) -> str:
    return f"삭제된 고객사({customer_id})"
