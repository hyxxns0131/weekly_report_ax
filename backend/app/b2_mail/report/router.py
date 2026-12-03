"""B2-01 보고서 조립 엔드포인트."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.b2_mail.input import B1Unavailable
from app.b2_mail.report import service
from app.core.auth.deps import current_token

router = APIRouter()


@router.post("/runs/{run_id}/report", response_model=service.ReportOut)
def build_report(
    run_id: int, token: Annotated[str | None, Depends(current_token)], source: str = "api"
) -> service.ReportOut:
    try:
        out, _ = service.build(run_id, token, source)
    except B1Unavailable as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    return out


class ReannounceBody(BaseModel):
    text: str | None = None


@router.get("/runs/{run_id}/report/reannounce", response_model=ReannounceBody)
def get_reannounce(run_id: int) -> ReannounceBody:
    """저장해 둔 재안내 글 (없으면 text=None)."""
    return ReannounceBody(text=service.get_reannounce(run_id))


@router.put("/runs/{run_id}/report/reannounce", response_model=ReannounceBody)
def put_reannounce(run_id: int, body: ReannounceBody) -> ReannounceBody:
    """새 개정이 없는 주에 섹션 2에 넣을 재안내 글 저장 (비우면 지움). 다시 조립하면 반영."""
    service.set_reannounce(run_id, body.text)
    return body


class SectionOrderBody(BaseModel):
    order: list[str]  # 섹션 이름: unfit, inspection, law, tip (부적합은 늘 맨 앞으로 고쳐 저장)


@router.get("/runs/{run_id}/report/order", response_model=SectionOrderBody)
def get_order(run_id: int) -> SectionOrderBody:
    """저장해 둔 섹션 순서 (없으면 기본 순서)."""
    return SectionOrderBody(order=service.get_section_order(run_id))


@router.put("/runs/{run_id}/report/order", response_model=SectionOrderBody)
def put_order(run_id: int, body: SectionOrderBody) -> SectionOrderBody:
    """섹션 순서 저장. 다시 조립하면 메일 본문 번호에 반영된다."""
    return SectionOrderBody(order=service.set_section_order(run_id, body.order))
