"""B1-12~14 법령 개정 엔드포인트."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.b1_select import closed
from app.b1_select.law import ai_summary, announced, notices, reannounce, service, targets
from app.b1_select.law import customers as law_customers
from app.b1_select.law.summarize import tidy_excerpt
from app.b1_select.match.customers import load_customers, load_error, names, typed_words
from app.b1_select.result import clean_articles
from app.core.auth.deps import require_login
from app.core.schema import CustomerMatch, LawChange
from app.core.storage import repo

router = APIRouter()


class ReannouncePatch(BaseModel):
    allowed: bool


class ReannounceState(BaseModel):
    allowed_ids: list[str]


@router.get("/runs/{run_id}/law/reannounce", response_model=list[reannounce.ReannounceItem])
def list_reannounce(run_id: int) -> list[reannounce.ReannounceItem]:
    """메일 탭(b2) 재안내 고르기 목록: 담당자가 허용한 기간 밖 법령과 붙여 넣을 글 (12-04).

    12-11: 저장한 재안내 글에 이름이 적힌 지난 법령(보고서 자동 생성이 고른 것)도 넣는다.
    메일 탭이 이 목록의 법령명 → id로 고객사 메일을 거르므로, 빠지면 모든 고객사에 들어간다.
    """
    return announced.mail_items(run_id)


@router.get("/runs/{run_id}/law/reannounce/candidates", response_model=list[announced.Candidate])
def reannounce_candidates(run_id: int, q: str | None = None) -> list[announced.Candidate]:
    """재안내 후보 (12-10): 예전에 안내한 법령 중 시행 6개월 전 ~ 시행 뒤 6개월.
    메일 탭·보고서 자동 생성 탭이 같은 후보를 쓰도록 b1에서 한 번만 계산한다(law/announced.py)."""
    try:
        return announced.candidates(run_id, q)  # q: 법령명·과거 메일 제목으로 찾기
    except KeyError as e:
        raise HTTPException(status_code=404, detail="실행을 찾을 수 없습니다") from e


@router.get("/runs/{run_id}/law/reannounce/allowed", response_model=ReannounceState)
def allowed_reannounce(run_id: int) -> ReannounceState:
    return ReannounceState(allowed_ids=reannounce.allowed_ids(run_id))


@router.put("/runs/{run_id}/law/{law_id}/reannounce", response_model=ReannounceState)
def put_reannounce(run_id: int, law_id: str, body: ReannouncePatch) -> ReannounceState:
    """[재안내 허용하기]·[허용 취소]. 기간 안 법령은 원래 메일로 가므로 허용하지 않는다."""
    closed.stop_if_closed(run_id)
    law = next((x for x in repo.list_law(run_id) if x.id == law_id), None)
    if law is None:
        raise HTTPException(status_code=404, detail="이 회차에 없는 법령입니다.")
    if body.allowed and not reannounce.out_of_period(run_id, law):
        raise HTTPException(status_code=409, detail="보고 기간 안 법령은 [확인]하면 메일로 갑니다.")
    return ReannounceState(allowed_ids=reannounce.set_allowed(run_id, law_id, body.allowed))


class LawMatchRow(CustomerMatch):
    customer_name: str
    products: list[str] = []  # 이 법령에 걸리는 고객사 품목 키워드 (12-09, 예: 물엿)


class LawCustomersPatch(BaseModel):
    customer_ids: list[str]
    matched: bool


@router.get("/runs/{run_id}/law/matches", response_model=list[LawMatchRow])
def list_law_matches(run_id: int) -> list[LawMatchRow]:
    """법령 카드의 🏢 관련 고객사 (12-07): AI 후보(늘 검토 필요) + 담당자 추가·제외."""
    n = names()
    by_id = {c.customer_id: c for c in load_customers()}
    laws = {law.id: law for law in notices.live_laws(run_id)}
    rows: list[LawMatchRow] = []
    for m in law_customers.run_matches(run_id):
        c, law = by_id.get(m.customer_id), laws.get(m.item_id)
        products = law_customers.products_of(law, c) if c and law else []
        products = (typed_words(c, products) or products) if c else products  # 입력된 글자로
        name = n.get(m.customer_id) or closed.deleted_name(m.customer_id)
        rows.append(LawMatchRow(**m.model_dump(), customer_name=name, products=products))
    return rows


@router.put("/runs/{run_id}/law/{law_id}/customers", response_model=list[LawMatchRow])
def put_law_customers(run_id: int, law_id: str, body: LawCustomersPatch) -> list[LawMatchRow]:
    """[+ 고객사 추가]·[고객사 전체에 넣기]·[제외]·[다시 포함]. 여러 곳을 한 번에 저장한다."""
    closed.stop_if_closed(run_id)
    if not any(x.id == law_id for x in repo.list_law(run_id)):
        raise HTTPException(status_code=404, detail="이 회차에 없는 법령입니다.")
    law_customers.set_staff(run_id, law_id, body.customer_ids, body.matched)
    return [r for r in list_law_matches(run_id) if r.item_id == law_id]


@router.get("/runs/{run_id}/law/customers", response_model=dict[str, list[str]])
def law_customers_for_mail(run_id: int) -> dict[str, list[str]]:
    """메일 탭(b2)용 {법령 id: [고객사 가명 ID]}.

    메일로 가는 법령(기간 안 [확인]·기간 밖 [재안내 허용])만, 담당자가 제외하지 않은 고객사.
    고객사가 없는 법령은 빈 목록.
    """
    why = load_error()
    if why and not closed.is_closed(run_id):  # 마감한 주는 마감 전 값 그대로 (law/customers.py)
        # 고객사 목록 없이 만들면 모든 법령이 '고객사 없음'이 된다 (12-09)
        raise HTTPException(status_code=503, detail=why)
    return law_customers.for_mail(run_id)


class LawPatch(BaseModel):
    final_summary: str | None = None
    related_food_types: list[str] | None = None


@router.post("/runs/{run_id}/law", response_model=service.LawFetchResult)
def fetch_law(run_id: int) -> service.LawFetchResult:
    closed.stop_if_closed(run_id)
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
        for law in notices.live_laws(run_id)
    ]


@router.patch("/law/{law_id}", response_model=LawChange)
def patch_law(law_id: str, body: LawPatch) -> LawChange:
    found = repo.get_law(law_id)
    if found is None:
        raise HTTPException(status_code=404, detail="법령 개정 항목을 찾을 수 없습니다.")
    run_id, law = found
    closed.stop_if_closed(run_id)
    if body.final_summary is not None:
        law.final_summary = body.final_summary or None
    if body.related_food_types is not None:
        law.related_food_types = body.related_food_types
    repo.save_law(run_id, law)
    return law


class TargetPatch(BaseModel):
    products: str = ""
    conditions: str = ""


@router.get("/runs/{run_id}/law/targets", response_model=dict[str, targets.LawTarget])
def list_targets(run_id: int) -> dict[str, targets.LawTarget]:
    """법령 카드의 대상 제품·조건 (12-09): 담당자 수정본이 있으면 그것, 없으면 AI 초안."""
    return targets.for_laws([law.id for law in notices.live_laws(run_id)])


@router.put("/law/{law_id}/target", response_model=targets.LawTarget)
def put_target(
    law_id: str, body: TargetPatch, user: Annotated[str, Depends(require_login)]
) -> targets.LawTarget:
    """대상 제품·조건 수정. 둘 다 비우면 AI 초안으로 돌아간다."""
    found = repo.get_law(law_id)
    if found is None:
        raise HTTPException(status_code=404, detail="법령 개정 항목을 찾을 수 없습니다.")
    closed.stop_if_closed(found[0])  # 이 법령이 든 가장 최근 주차
    targets.save(law_id, body.products, body.conditions, user)
    return targets.get(law_id)


@router.get("/runs/{run_id}/summaries", response_model=dict[str, ai_summary.Summary])
def list_summaries(run_id: int) -> dict[str, ai_summary.Summary]:
    """저장해 둔 법령·공문 요약 {law id 또는 원문 항목 id: 요약}. 새로 만들지 않는다."""
    return ai_summary.cached(run_id)


@router.post("/runs/{run_id}/summaries", response_model=dict[str, ai_summary.Summary])
def build_summaries(run_id: int) -> dict[str, ai_summary.Summary]:
    """없는 요약만 AI로 만든다(AI가 꺼져 있으면 원문 발췌)."""
    return ai_summary.build(run_id)
