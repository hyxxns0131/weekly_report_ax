"""B2-05·08 Gmail 초안함 저장·승인·발송 엔드포인트."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.b2_mail.draft.customer import is_dropped
from app.b2_mail.draft.service import mail_config
from app.b2_mail.send import approve, archive, gmail_draft, manual_sent, send, service
from app.core.auth.deps import require_login
from app.core.config import get_settings
from app.core.schema import MailDraft, MailStatus
from app.core.storage import repo

router = APIRouter()


class ApproveBody(BaseModel):
    acknowledge_warnings: bool = False


class SendInfo(BaseModel):
    mail_send_enabled: bool
    staff_to_count: int  # 담당자용 받는 사람 수 (주소 값은 내보내지 않는다)
    body_format: str  # "html" | "text" (mail.json)


def _draft(draft_id: int) -> MailDraft:
    d = repo.get_draft(draft_id)
    if d is None:
        raise HTTPException(status_code=404, detail="초안을 찾을 수 없습니다.")
    return d


@router.get("/send/info", response_model=SendInfo)
def send_info() -> SendInfo:
    raw = get_settings().gmail_staff_to
    return SendInfo(
        mail_send_enabled=get_settings().mail_send_enabled,
        staff_to_count=len([a for a in raw.split(",") if a.strip()]),
        body_format=str(mail_config().get("body_format", "html")),
    )


@router.post("/drafts/{draft_id}/gmail-draft", response_model=MailDraft)
def to_gmail(draft_id: int) -> MailDraft:
    d = _draft(draft_id)
    if is_dropped(d):
        raise HTTPException(
            status_code=409, detail="이번 주 안내 대상에서 빠진 고객사 초안이라 저장할 수 없습니다."
        )
    # Gmail 초안함의 메일은 Gmail에서 바로 보낼 수 있다.
    # 승인 없이 나가지 않게 승인한 초안만 저장한다.
    if d.status == MailStatus.draft:
        raise HTTPException(
            status_code=409, detail="먼저 [승인]해 주세요. 승인한 초안만 Gmail 초안함에 저장합니다."
        )
    try:
        gid = gmail_draft.save_to_gmail(d)
    except gmail_draft.GmailLocked as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except gmail_draft.GmailNotReady as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except gmail_draft.GmailFailed as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    repo.update_draft(draft_id, gmail_draft_id=gid)
    return _draft(draft_id)


@router.post("/drafts/{draft_id}/approve", response_model=MailDraft)
def approve_draft(
    draft_id: int, body: ApproveBody, user: Annotated[str, Depends(require_login)]
) -> MailDraft:
    try:
        approve.approve(_draft(draft_id), user, body.acknowledge_warnings)
    except approve.ApproveError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _draft(draft_id)


@router.post("/drafts/{draft_id}/send", response_model=MailDraft)
def send_draft(draft_id: int, user: Annotated[str, Depends(require_login)]) -> MailDraft:
    """보낸 뒤 드라이브에 보관한다(B2-08). 보관 실패는 발송을 되돌리지 않고 보관 기록에만 남는다."""
    try:
        service.send_then_archive(_draft(draft_id), user)
    except send.SendRejected as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e
    return _draft(draft_id)


@router.post("/drafts/{draft_id}/mark-sent", response_model=MailDraft)
def mark_sent(draft_id: int) -> MailDraft:
    """직접 보낸 메일을 '보냄'으로 표시 (주차 마감 체크리스트, 12/7). 승인 전이면 409."""
    try:
        manual_sent.mark_sent(_draft(draft_id))
    except manual_sent.ManualSentError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _draft(draft_id)


@router.post("/drafts/{draft_id}/unmark-sent", response_model=MailDraft)
def unmark_sent(draft_id: int) -> MailDraft:
    """잘못 체크한 '보냄' 되돌리기 → 승인됨. Gmail로 보낸 메일은 409."""
    try:
        manual_sent.unmark_sent(_draft(draft_id))
    except manual_sent.ManualSentError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _draft(draft_id)


@router.post("/drafts/{draft_id}/archive", response_model=archive.ArchiveRecord)
def archive_draft(
    draft_id: int, user: Annotated[str, Depends(require_login)]
) -> archive.ArchiveRecord:
    """[드라이브에 보관]: 승인했거나 발송한 메일만.

    발송 꺼짐 상태에서 직접 보낸 메일, 보관 실패 뒤 다시 보관할 때 쓴다.
    """
    try:
        return archive.archive_draft(_draft(draft_id), user)
    except archive.ArchiveError as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e


@router.get("/runs/{run_id}/archive", response_model=archive.ArchiveState)
def archive_state(run_id: int) -> archive.ArchiveState:
    return archive.state(run_id)
