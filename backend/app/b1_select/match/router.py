"""B1-11 관련 고객사 판단 엔드포인트."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.b1_select import closed
from app.b1_select.classify.by_customer import pending, relabel
from app.b1_select.match import customer_sync
from app.b1_select.match.cross_check import service as cross_check_service
from app.b1_select.match.cross_check import store as cross_check_store
from app.b1_select.match.customers import known, load_customers, names, typed_words
from app.b1_select.match.reason import words_in
from app.core.auth.deps import require_login
from app.core.schema import Confidence, CustomerMatch, Label, MatchRule
from app.core.storage import local_db, repo

router = APIRouter()


class MatchRow(CustomerMatch):
    customer_name: str
    item_title: str
    item_url: str | None
    keywords: list[str] = []  # 걸린 고객사 키워드, 입력된 글자 그대로 (12-09, 화면 'A사(와인)')


class MatchPatch(BaseModel):
    final_matched: bool


@router.get("/runs/{run_id}/matches", response_model=list[MatchRow])
def list_matches(run_id: int) -> list[MatchRow]:
    customer_sync.check()  # 화주 목록이 바뀌었으면 열린 주를 먼저 다시 판단 (12-12 KHS)
    n = names()
    raws = {r.id: r for r in repo.list_raw(run_id)}
    by_id = {c.customer_id: c for c in load_customers()}
    return [
        MatchRow(
            **m.model_dump(),
            customer_name=n.get(m.customer_id) or closed.deleted_name(m.customer_id),
            item_title=raws[m.item_id].title if m.item_id in raws else m.item_id,
            item_url=raws[m.item_id].url if m.item_id in raws else None,
            keywords=typed_words(by_id[m.customer_id], words_in(m.reason))
            if m.customer_id in by_id
            else [],
        )
        for m in closed.kept(run_id, repo.list_matches(run_id))
    ]


@router.patch("/matches/{item_id}/{customer_id}", response_model=CustomerMatch)
def patch_match(
    item_id: str,
    customer_id: str,
    body: MatchPatch,
    user: Annotated[str, Depends(require_login)],
) -> CustomerMatch:
    if repo.get_raw(item_id) is None:
        raise HTTPException(status_code=404, detail="항목을 찾을 수 없습니다.")
    closed.stop_if_item_closed(item_id)
    existing = {m.customer_id: m for m in repo.list_matches_for_item(item_id)}
    m = existing.get(customer_id) or CustomerMatch(
        item_id=item_id,
        customer_id=customer_id,
        ai_matched=False,
        rule=MatchRule.food_type_only,
        confidence=Confidence.medium,
        reason="담당자가 직접 추가",
    )
    m.final_matched = body.final_matched
    repo.save_match(m)
    relabel(item_id)  # 고객사를 추가·제외하면 부적합·검사지시의 AI 선별도 다시 정한다
    follow_customers(item_id, body.final_matched, user)
    return m


def _live(m: CustomerMatch) -> bool:
    return m.final_matched if m.final_matched is not None else m.ai_matched


def follow_customers(item_id: str, included: bool, user: str) -> None:
    """담당자가 고객사를 빼고 넣은 결과를 항목 선별에 따라 맞춘다 (12-04 사용자 결정).

    - 관련·검토 필요 항목에서 고객사를 모두 제외해 남은 고객사가 없으면 → 무관 (받을 고객사
      없는 건이 메일로 가지 않게).
    - 무관 항목에 고객사를 넣으면(다시 포함·추가) → 관련.
    담당자가 직접 한 일이므로 final_label로 저장하고 누가·언제를 남긴다.
    """
    sel = repo.get_selection(item_id)
    if sel is None:
        return
    now = sel.final_label or sel.ai_label
    ms = known(repo.list_matches_for_item(item_id))
    alive = any(_live(m) for m in ms)
    if not included and now in (Label.relevant, Label.review_needed) and not alive:
        sel.final_label = Label.irrelevant
    elif included and now == Label.irrelevant and alive:
        sel.final_label = Label.relevant
    elif sel.final_label == Label.review_needed and alive and not pending(ms):
        # 12-09: 담당자가 카드를 검토 필요로 두고 고객사를 하나씩 정해 △가 다 없어지면 → 관련
        sel.final_label = Label.relevant
    else:
        return
    sel.reviewed_by = user
    sel.reviewed_at = local_db.now_kst()
    repo.save_selection(sel)


@router.post("/runs/{run_id}/cross-check")
def run_cross_check(run_id: int) -> cross_check_service.CrossCheckResult:
    """AI 교차검증: 규칙이 확정하지 않은 고객사(△·✖)를 두 AI가 원문을 읽고 다시 본다 (12-12)."""
    closed.stop_if_closed(run_id)
    return cross_check_service.run(run_id)


@router.get("/runs/{run_id}/cross-check")
def get_cross_check(run_id: int) -> dict[str, object]:
    """지난 교차검증 기록(두 AI 원래 답)과 지금 쓸 수 있는지."""
    return {
        "off_reason": cross_check_service.off_reason(),
        "records": cross_check_store.load_log().get(str(run_id), {}),
    }
