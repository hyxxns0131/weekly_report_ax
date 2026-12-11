"""B2-05·08 Gmail 초안함 저장·승인·발송 엔드포인트."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.b2_mail.draft.customer import is_dropped
from app.b2_mail.draft.service import mail_config
from app.b2_mail.send import approve, archive, gmail_draft, manual_sent, send
from app.core.auth.deps import current_token, require_login
from app.core.config import get_settings
from app.core.schema import MailDraft, MailKind, MailStatus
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
def to_gmail(draft_id: int, token: Annotated[str | None, Depends(current_token)]) -> MailDraft:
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
        names = gmail_draft.customer_names(token) if d.kind == MailKind.customer else None
        gid = gmail_draft.save_to_gmail(d, names=names)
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
def send_draft(
    draft_id: int,
    user: Annotated[str, Depends(require_login)],
    token: Annotated[str | None, Depends(current_token)],
) -> MailDraft:
    """Gmail로 보낸다 (화면 버튼은 12/3에 뺌).

    드라이브 저장은 주차 마감 때 담당자용 요약만 따로 한다 (12/10).
    """
    try:
        send.send(_draft(draft_id), token)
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


@router.post("/runs/{run_id}/archive", response_model=archive.ArchiveRecord)
def archive_week(
    run_id: int, user: Annotated[str, Depends(require_login)]
) -> archive.ArchiveRecord:
    """그 주 담당자용 요약 메일 1통을 드라이브에 저장 (B2-08, 12/10 SAMC 7번 답).

    주차 마감 직후 화면이 자동으로 부르고, 실패하면 마감 칸 [다시 저장]으로 다시 부른다.
    """
    try:
        return archive.archive_week(run_id, user)
    except archive.ArchiveError as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e


@router.get("/runs/{run_id}/archive", response_model=archive.ArchiveState)
def archive_state(run_id: int) -> archive.ArchiveState:
    return archive.state(run_id)


@router.get("/archive/history", response_model=list[archive.HistoryItem])
def archive_history() -> list[archive.HistoryItem]:
    """지난 담당자용 요약 메일 이력 (프로그램 안, 최신 주가 먼저)."""
    return archive.history()
