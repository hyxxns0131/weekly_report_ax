"""주차 마감 (C-06, 12/7 KHW).

메일을 보낸 뒤 체크리스트를 채워 그 주를 마감하면 바로 다음 주(월~일)가 열린다.
날짜가 지나도 저절로 넘어가지 않는다.
월요일에 지난주 메일을 마저 보내고, 마감한 그날부터 새 주를 수집한다.

체크리스트:
- 담당자용 메일 승인 (자동 확인)
- 보낼 고객사 메일 모두 승인 (자동 확인, 안내 대상에서 빠진 고객사는 뺀다)
- 메일 프로그램에서 실제로 보냄 (담당자가 직접 체크: 발송은 프로그램 밖에서 한다, AGENTS.md 0-7)
"""

from pydantic import BaseModel

from app.core.storage import local_db

DONE = {"approved", "sent"}

TEXT = {
    "staff": "담당자용 메일 승인",
    "staff_none": "담당자용 메일 초안이 아직 없어요",
    "staff_wait": "담당자용 메일이 아직 승인 전이에요",
    "customers": "보낼 고객사 메일 모두 승인",
    "customers_none": "이번 주 보낼 고객사 메일이 없어요",
    "customers_wait": "승인 전 고객사 메일 {n}통",
    "sent": "메일 프로그램에서 메일을 보냈어요",
    "sent_note": "프로그램 밖에서 보내서 직접 체크해 주세요",
}


class CheckItem(BaseModel):
    key: str
    label: str
    ok: bool
    auto: bool  # True면 프로그램이 확인, False면 담당자가 체크
    note: str = ""


class CloseCheck(BaseModel):
    run_id: int
    closed: bool
    items: list[CheckItem]
    ready: bool  # 자동 확인 항목이 모두 됐는지 (담당자 체크는 마감할 때 함께 보낸다)


class CloseError(ValueError):
    """마감할 수 없을 때 (화면에 그대로 띄우는 문구)."""


def check(run: local_db.RunRow) -> CloseCheck:
    mails = local_db.run_mails(run.id)
    staff = [m for m in mails if m.kind == "staff_summary"]
    customers = [m for m in mails if m.kind == "customer" and not m.dropped]
    waiting = [m for m in customers if m.status not in DONE]

    staff_ok = bool(staff) and all(m.status in DONE for m in staff)
    staff_note = "" if staff_ok else TEXT["staff_wait"] if staff else TEXT["staff_none"]
    if not customers:
        cust_note = TEXT["customers_none"]
    elif waiting:
        cust_note = TEXT["customers_wait"].format(n=len(waiting))
    else:
        cust_note = ""

    items = [
        CheckItem(key="staff", label=TEXT["staff"], ok=staff_ok, auto=True, note=staff_note),
        CheckItem(
            key="customers", label=TEXT["customers"], ok=not waiting, auto=True, note=cust_note
        ),
        CheckItem(key="sent", label=TEXT["sent"], ok=False, auto=False, note=TEXT["sent_note"]),
    ]
    return CloseCheck(
        run_id=run.id,
        closed=run.closed_at is not None,
        items=items,
        ready=all(i.ok for i in items if i.auto),
    )


def close(run: local_db.RunRow, user: str, sent_confirmed: bool) -> local_db.RunRow:
    """마감하고 다음 주 실행을 돌려준다. 이미 마감했으면 다음 주만 확인해 돌려준다."""
    if run.closed_at is None:
        result = check(run)
        missing = [i.label for i in result.items if i.auto and not i.ok]
        if missing:
            raise CloseError(f"아직 마감할 수 없어요: {', '.join(missing)}")
        if not sent_confirmed:
            raise CloseError(f"'{TEXT['sent']}'를 체크해 주세요")
        local_db.close_run(run.id, user)
    return local_db.open_next_run(run, user)
