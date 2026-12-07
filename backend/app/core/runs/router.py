"""주간 실행·현황·알림 엔드포인트 (C-06)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.auth.deps import require_login
from app.core.runs import close, notices
from app.core.runs.service import RunStatus, run_status
from app.core.storage import local_db

router = APIRouter(tags=["core: runs"])


class RunCreate(BaseModel):
    reference_date: date | None = None


class CloseBody(BaseModel):
    sent_confirmed: bool = False  # "메일 프로그램에서 메일을 보냈어요" 체크


@router.post("/runs", response_model=local_db.RunRow)
def create_run(body: RunCreate, user: Annotated[str, Depends(require_login)]) -> local_db.RunRow:
    """기준일을 주면 그 주로 새로 만든다(첫 주차·테스트).

    기준일이 없으면 지금 일할 주차를 돌려준다(마감 방식, 12/7).
    마감 전이면 그 주, 마감했으면 다음 주.
    """
    if body.reference_date is not None:
        return local_db.create_run(body.reference_date.isoformat(), created_by=user)
    return local_db.open_current_run(local_db.now_kst().date(), created_by=user)


@router.get("/runs", response_model=list[local_db.RunRow])
def list_runs() -> list[local_db.RunRow]:
    """보고 주차 드롭다운: 최신 주차가 먼저 (12/7)."""
    return local_db.list_runs()


@router.get("/runs/latest", response_model=local_db.RunRow | None)
def latest_run() -> local_db.RunRow | None:
    return local_db.latest_run()


def _run_or_404(run_id: int) -> local_db.RunRow:
    run = local_db.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.")
    return run


@router.get("/runs/{run_id}/close", response_model=close.CloseCheck)
def close_check(run_id: int) -> close.CloseCheck:
    """마감 체크리스트 (12/7)."""
    return close.check(_run_or_404(run_id))


@router.post("/runs/{run_id}/close", response_model=local_db.RunRow)
def close_run(
    run_id: int, body: CloseBody, user: Annotated[str, Depends(require_login)]
) -> local_db.RunRow:
    """그 주를 마감하고 다음 주 실행을 돌려준다. 체크가 안 끝났으면 409."""
    try:
        return close.close(_run_or_404(run_id), user, body.sent_confirmed)
    except close.CloseError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.post("/runs/{run_id}/reopen", response_model=local_db.RunRow)
def reopen_run(run_id: int) -> local_db.RunRow:
    """마감 풀기. 이미 열린 다음 주는 그대로 둔다."""
    _run_or_404(run_id)
    local_db.reopen_run(run_id)
    return _run_or_404(run_id)


@router.get("/runs/{run_id}/status", response_model=RunStatus)
def get_status(run_id: int) -> RunStatus:
    run = local_db.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.")
    return run_status(run)


@router.get("/runs/{run_id}/notices", response_model=notices.NoticeList)
def get_notices(run_id: int) -> notices.NoticeList:
    if local_db.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.")
    return notices.list_notices(run_id)


class NoticeMark(BaseModel):
    action: notices.NoticeAction
    run_id: int | None = None


@router.patch("/notices/{notice_id:path}", response_model=local_db.NoticeState)
def patch_notice(
    notice_id: str, body: NoticeMark, user: Annotated[str, Depends(require_login)]
) -> local_db.NoticeState:
    """읽음·지움. 기록자는 로그인한 사용자 (DESIGN.md 3-2)."""
    return notices.mark(notice_id, body.run_id, body.action, user)
