"""주차 마감 (C-06, 12/7 KHW).

마감 = "그 주 메일을 다 예약했다"는 기록이다.
담당자는 마감일(그 주 마지막 평일)에 메일을 예약하고(월요일 8시 도착)
체크리스트를 채워 마감한다. 다음 주는 마감과 상관없이 날짜로 열린다 (local_db.open_current_run).

체크리스트 = 그 주에 보내야 할 메일 하나씩 (담당자용 요약 1통 + 안내 대상 고객사마다 1통).
담당자가 메일 프로그램에서 예약한 뒤 "보냄"을 체크한다 (b2 send/manual_sent.py, 상태 sent).
승인은 보내기 전 단계라 따로 줄을 두지 않는다: 승인 전 메일은 체크할 수 없게 화면이 막는다.
"""

from pydantic import BaseModel

from app.core.storage import local_db

TEXT = {
    "no_staff": "담당자용 메일 초안이 아직 없어요",
    "not_sent": "아직 안 보낸 메일 {n}통",
}


class MailCheck(BaseModel):
    draft_id: int
    kind: str  # staff_summary | customer
    customer_id: str | None = None  # 가명 ID. 이름은 화면에서 붙인다
    status: str  # draft | approved | sent
    sent: bool


class CloseCheck(BaseModel):
    run_id: int
    closed: bool
    mails: list[MailCheck]  # 담당자용이 먼저, 그다음 고객사 (안내 대상에서 빠진 고객사는 뺀다)
    ready: bool  # 담당자용 메일이 있고 모든 메일을 보냈는지
    note: str = ""  # 마감할 수 없는 까닭 (ready면 빈칸)


class CloseError(ValueError):
    """마감할 수 없을 때 (화면에 그대로 띄우는 문구)."""


def check(run: local_db.RunRow) -> CloseCheck:
    mails = [
        MailCheck(
            draft_id=m.id,
            kind=m.kind,
            customer_id=m.customer_id,
            status=m.status,
            sent=m.status == "sent",
        )
        for m in local_db.run_mails(run.id)
        if not m.dropped
    ]
    unsent = [m for m in mails if not m.sent]
    if not any(m.kind == "staff_summary" for m in mails):
        note = TEXT["no_staff"]
    elif unsent:
        note = TEXT["not_sent"].format(n=len(unsent))
    else:
        note = ""
    return CloseCheck(
        run_id=run.id, closed=run.closed_at is not None, mails=mails, ready=not note, note=note
    )


def close(run: local_db.RunRow, user: str) -> local_db.RunRow:
    """마감을 기록하고 그 주 실행을 돌려준다. 이미 마감했으면 그대로 돌려준다."""
    if run.closed_at is None:
        result = check(run)
        if not result.ready:
            raise CloseError(f"아직 마감할 수 없어요: {result.note}")
        local_db.close_run(run.id, user)
    closed = local_db.get_run(run.id)
    assert closed is not None
    return closed
