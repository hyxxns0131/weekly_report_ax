"""보고서 자동 생성 엔드포인트 (KHS, 12-10). /api/core/auto-report/…"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.auth.deps import current_token, require_login
from app.core.auto_report import service

router = APIRouter(prefix="/auto-report", tags=["core: auto-report"])


@router.get("/status", response_model=service.Status)
def get_status() -> service.Status:
    """이번 주 주차·마감 상태와 마지막 작업 진행 상황 (화면이 몇 초마다 읽는다)."""
    return service.status()


@router.post("/run", response_model=service.Job)
def run(
    user: Annotated[str, Depends(require_login)],
    token: Annotated[str | None, Depends(current_token)],
) -> service.Job:
    """[메일 한 번에 만들기]: 뒤에서 시작하고 바로 돌려준다. 진행은 /status로 본다."""
    try:
        return service.start(user, token)
    except (service.Busy, service.Closed) as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.post("/{run_id}/to-gmail", response_model=service.GmailOut)
def to_gmail(
    run_id: int,
    user: Annotated[str, Depends(require_login)],
    token: Annotated[str | None, Depends(current_token)],
) -> service.GmailOut:
    """[Gmail 임시보관함에 넣기]: 경고 없는 초안 승인 + Gmail 초안함 저장. 발송하지 않는다."""
    try:
        return service.to_gmail(run_id, user, token)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except service.Closed as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
