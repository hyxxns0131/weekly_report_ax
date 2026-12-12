"""보고서 자동 생성 엔드포인트 (KHS, 12-10). /api/core/auto-report/…"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.auth.deps import current_token, require_login
from app.core.auto_report import freshness, service

router = APIRouter(prefix="/auto-report", tags=["core: auto-report"])


@router.get("/status", response_model=service.Status)
def get_status(run_id: int | None = None) -> service.Status:
    """주차·마감 상태와 마지막 작업 진행 상황 (화면이 몇 초마다 읽는다).

    run_id: 화면 맨 위 '보고 주차'에서 고른 주차 (12/12 HS). 없으면 오늘 날짜의 주차.
    """
    try:
        return service.status(run_id=run_id)
    except service.NoRun as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post("/run", response_model=service.Job)
def run(
    user: Annotated[str, Depends(require_login)],
    token: Annotated[str | None, Depends(current_token)],
    run_id: int | None = None,
) -> service.Job:
    """[메일 한 번에 만들기]: 뒤에서 시작하고 바로 돌려준다. 진행은 /status로 본다.

    run_id: 고른 보고 주차 (12/12 HS). 그 주 수집 기간으로 수집하고 그 주 메일을 만든다.
    """
    try:
        return service.start(user, token, run_id=run_id)
    except service.NoRun as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except (service.Busy, service.Closed) as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.post("/remake", response_model=service.Job)
def remake(
    user: Annotated[str, Depends(require_login)],
    token: Annotated[str | None, Depends(current_token)],
    run_id: int | None = None,
) -> service.Job:
    """[메일 다시 만들기] (12/11): 수집은 건너뛰고 지금 자료로 메일까지 다시 만든다."""
    try:
        return service.start(user, token, mail_only=True, run_id=run_id)
    except service.NoRun as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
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


@router.get("/{run_id}/reannounce", response_model=service.ReannounceView)
def get_reannounce(run_id: int) -> service.ReannounceView:
    """[AI가 고른 재안내]: b1 후보(안내한 법령, 시행 ±6개월) + 고객사마다 AI가 넣은 결과."""
    try:
        return service.reannounce_view(run_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post("/{run_id}/reannounce/redo", response_model=service.ReannounceView)
def redo_reannounce(run_id: int) -> service.ReannounceView:
    """메일 탭에서 쓴 재안내 글 대신 AI가 다시 고른다. 메일 반영은 [메일 다시 만들기]."""
    try:
        return service.redo_reannounce(run_id, date.today().isoformat())
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except service.Closed as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get("/{run_id}/freshness", response_model=freshness.Freshness)
def get_freshness(
    run_id: int, token: Annotated[str | None, Depends(current_token)]
) -> freshness.Freshness:
    """메일을 만든 뒤 자료(선별·고객사·법령·재안내·팁·섹션)가 바뀌었는지. 2·4번 탭이 같이 읽는다."""
    return freshness.check(run_id, token)
