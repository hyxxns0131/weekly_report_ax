"""B1-12~14 법령 개정 엔드포인트."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.b1_select.law import ai_summary, reannounce, service
from app.b1_select.law.summarize import tidy_excerpt
from app.b1_select.result import clean_articles
from app.core.schema import LawChange
from app.core.storage import repo

router = APIRouter()


class ReannouncePatch(BaseModel):
    allowed: bool


class ReannounceState(BaseModel):
    allowed_ids: list[str]


@router.get("/runs/{run_id}/law/reannounce", response_model=list[reannounce.ReannounceItem])
def list_reannounce(run_id: int) -> list[reannounce.ReannounceItem]:
    """메일 탭(b2) 재안내 고르기 목록: 담당자가 허용한 기간 밖 법령과 붙여 넣을 글 (12-04)."""
    return reannounce.items(run_id)


@router.get("/runs/{run_id}/law/reannounce/allowed", response_model=ReannounceState)
def allowed_reannounce(run_id: int) -> ReannounceState:
    return ReannounceState(allowed_ids=reannounce.allowed_ids(run_id))


@router.put("/runs/{run_id}/law/{law_id}/reannounce", response_model=ReannounceState)
def put_reannounce(run_id: int, law_id: str, body: ReannouncePatch) -> ReannounceState:
    """[재안내 허용하기]·[허용 취소]. 기간 안 법령은 원래 메일로 가므로 허용하지 않는다."""
    law = next((x for x in repo.list_law(run_id) if x.id == law_id), None)
    if law is None:
        raise HTTPException(status_code=404, detail="이 회차에 없는 법령입니다.")
    if body.allowed and not reannounce.out_of_period(run_id, law):
        raise HTTPException(status_code=409, detail="보고 기간 안 법령은 [확인]하면 메일로 갑니다.")
    return ReannounceState(allowed_ids=reannounce.set_allowed(run_id, law_id, body.allowed))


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
    """화면용 목록. 조문의 HTML 태그·법제처 화면 안내문을 지우고 예전 발췌 끝을 정리해 보여 준다.
    저장된 원래 값은 그대로 둔다 (메일 탭 result.py와 같은 정리, 12-03 KHW 피드백)."""
    return [
        law.model_copy(
            update={
                "articles": clean_articles(law.articles),
                "ai_summary": tidy_excerpt(law.ai_summary),
            }
        )
        for law in repo.list_law(run_id)
    ]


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
