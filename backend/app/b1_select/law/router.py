"""B1-12~14 법령 개정 엔드포인트."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.b1_select.law import ai_summary, service
from app.core.schema import LawChange
from app.core.storage import repo

router = APIRouter()


class LawPatch(BaseModel):
    final_summary: str | None = None
    related_food_types: list[str] | None = None


@router.post("/runs/{run_id}/law", response_model=service.LawFetchResult)
def fetch_law(run_id: int) -> service.LawFetchResult:
    try:
        return service.fetch(run_id)
    except KeyError as e:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.") from e


@router.get("/runs/{run_id}/law", response_model=list[LawChange])
def list_law(run_id: int) -> list[LawChange]:
    return repo.list_law(run_id)


@router.patch("/law/{law_id}", response_model=LawChange)
def patch_law(law_id: str, body: LawPatch) -> LawChange:
    found = repo.get_law(law_id)
    if found is None:
        raise HTTPException(status_code=404, detail="법령 개정 항목을 찾을 수 없습니다.")
    run_id, law = found
    if body.final_summary is not None:
        law.final_summary = body.final_summary or None
    if body.related_food_types is not None:
        law.related_food_types = body.related_food_types
    repo.save_law(run_id, law)
    return law


@router.get("/runs/{run_id}/summaries", response_model=dict[str, ai_summary.Summary])
def list_summaries(run_id: int) -> dict[str, ai_summary.Summary]:
    """저장해 둔 법령·공문 요약 {law id 또는 원문 항목 id: 요약}. 새로 만들지 않는다."""
    return ai_summary.cached(run_id)


@router.post("/runs/{run_id}/summaries", response_model=dict[str, ai_summary.Summary])
def build_summaries(run_id: int) -> dict[str, ai_summary.Summary]:
    """없는 요약만 AI로 만든다(AI가 꺼져 있으면 원문 발췌)."""
    return ai_summary.build(run_id)
