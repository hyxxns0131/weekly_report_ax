"""B2-02~04 메일 초안 엔드포인트."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.b2_mail.draft import history, service
from app.b2_mail.input import B1Unavailable
from app.b2_mail.send import mail_html
from app.core.auth.deps import current_token, require_login
from app.core.schema import MailDraft
from app.core.storage import repo

log = logging.getLogger(__name__)
router = APIRouter()


class DraftPatch(BaseModel):
    final_body: str


class HtmlIn(BaseModel):
    """body: 글상자에 지금 있는 글(저장 전이어도 됨). 비우면 저장된 본문(final_body 우선)."""

    body: str | None = None
    # 메일 모양에서 바로 고치기(3단계): 줄·표 칸마다 위치 표시(data-…)를 붙인다.
    # 복사에는 쓰지 않는다.
    marks: bool = False


class HtmlOut(BaseModel):
    html: str
    text: str


@router.post("/runs/{run_id}/drafts", response_model=list[MailDraft])
def make_drafts(
    run_id: int, token: Annotated[str | None, Depends(current_token)], source: str = "api"
) -> list[MailDraft]:
    try:
        drafts = service.generate(run_id, token, source)
    except B1Unavailable as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e
    # 12/11 HS: 보고서 자동 생성 탭과 결과가 같도록 '확인 필요' 줄을 같은 AI 정리로 채운다
    # (core/auto_report/ai_polish). 담당자가 고친 본문(final_body)은 건드리지 않는다.
    # AI가 꺼졌거나 실패하면 초안은 그대로 둔다.
    from app.core.auto_report import ai_polish

    try:
        ai_polish.polish(run_id, token, source)
    except Exception:  # noqa: BLE001 - 정리만 실패한 것이라 초안은 그대로 쓴다
        log.warning("메일 경고 정리 실패 (run %s)", run_id, exc_info=True)
    return [repo.get_draft(d.id) or d for d in drafts]


@router.get("/runs/{run_id}/drafts", response_model=list[MailDraft])
def list_drafts(run_id: int) -> list[MailDraft]:
    return repo.list_drafts(run_id)


@router.patch("/drafts/{draft_id}", response_model=MailDraft)
def patch_draft(
    draft_id: int,
    body: DraftPatch,
    user: Annotated[str, Depends(require_login)],
    token: Annotated[str | None, Depends(current_token)],
    source: str = "api",
) -> MailDraft:
    try:
        return service.save_edit(draft_id, body.final_body, user, token, source)
    except service.DraftNotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except service.DraftLocked as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get("/drafts/{draft_id}/history")
def draft_history(draft_id: int) -> list[dict[str, Any]]:
    return history.list_for(draft_id)


@router.post("/drafts/{draft_id}/html", response_model=HtmlOut)
def draft_html(draft_id: int, req: HtmlIn) -> HtmlOut:
    """[복사]·[메일 모양 보기]용 메일 HTML (표·"출처" 글자 링크). 규칙은 send/mail_html.py."""
    d = repo.get_draft(draft_id)
    if d is None:
        raise HTTPException(status_code=404, detail=f"초안 {draft_id}이 없습니다")
    text = req.body if req.body is not None else (d.final_body or d.ai_body)
    return HtmlOut(html=mail_html.to_html(text, marks=req.marks), text=mail_html.to_plain(text))
