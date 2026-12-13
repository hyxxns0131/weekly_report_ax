"""B2-05 직접 보낸 메일 표시 (12/7 KHW).

화면에서 [Gmail 발송]을 뺀 뒤(12/3) 담당자는 승인 → [복사] → 자기 메일 프로그램에서 보낸다.
프로그램은 보냈는지 알 수 없어서, 주차 마감 체크리스트에서 메일마다 "보냄"을 직접 체크한다.

- 승인한 메일만 "보냄"으로 바꿀 수 있다 (승인 없이 나간 메일이 없게, AGENTS.md 0-7).
- 보냄으로 바꾸면 고치기·다시 만들기가 막힌다 (Gmail로 보낸 메일과 같다, B2-04).
- 잘못 체크했으면 되돌릴 수 있다. Gmail로 실제 보낸 메일(gmail_message_id 있음)은 되돌리지 않는다.
"""

from app.b2_mail.draft.customer import is_dropped
from app.core.schema import MailDraft, MailStatus
from app.core.storage import repo
from app.core.storage.local_db import now_kst


class ManualSentError(ValueError):
    """바꿀 수 없을 때 (화면에 그대로 띄우는 문구)."""


def mark_sent(d: MailDraft) -> None:
    if is_dropped(d):
        raise ManualSentError("이번 주 안내 대상에서 빠진 고객사 메일입니다. 보내지 마세요.")
    if d.status == MailStatus.sent:
        return
    if d.status != MailStatus.approved or not (d.approved_by and d.approved_at):
        raise ManualSentError("승인한 메일만 보냄으로 표시할 수 있어요. 먼저 [승인]해 주세요.")
    repo.update_draft(d.id, status=MailStatus.sent.value, sent_at=now_kst())


def unmark_sent(d: MailDraft) -> None:
    if d.status != MailStatus.sent:
        return
    if d.gmail_message_id:
        raise ManualSentError("Gmail로 보낸 메일이라 되돌릴 수 없어요.")
    repo.update_draft(d.id, status=MailStatus.approved.value, sent_at=None)
