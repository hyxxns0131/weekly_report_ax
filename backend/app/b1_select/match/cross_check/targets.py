"""AI 교차검증에 보낼 정보와 고객사 고르기.

판단 단위는 "정보 1건 × 고객사 1곳" 짝이다 (12-12 사용자 결정). 카드 라벨은 짝 결과로 다시 정한다.
- ✔ 확정 짝(담당자가 정함, 또는 규칙 신뢰도 높음)은 보내지 않는다.
  담당자가 ✖로 정한 짝도 보내지 않는다.
- △ 검토 필요 짝, ✖ 관련 없음 짝(규칙이 아무것도 못 찾음)을 보낸다.
- 담당자가 카드 라벨(final_label)을 정한 정보는 통째로 보내지 않는다 (AGENTS.md 0-5).
- 키워드·품목·담당자 키워드가 하나도 없는 고객사는 판단하지 않는다 (12-12 사용자 결정).
- 부적합·검사지시를 먼저, 그다음 법령·정책 소식·공지 순서. max_items를 넘으면 남은 수를 알린다.
"""

from typing import Any

from pydantic import BaseModel, Field

from app.b1_select.match.customers import Customer
from app.core.schema import Category, Confidence, CustomerMatch
from app.core.storage import repo

FIRST = {Category.unfit, Category.inspection_order}


class Target(BaseModel):
    item_id: str
    category: Category | None
    customer_ids: list[str] = Field(default_factory=list)  # AI가 판단할 고객사


def sure(m: CustomerMatch) -> bool:
    """사람이 정했거나(✔·✖ 모두) 규칙이 신뢰도 높음으로 붙인 짝 = 다시 보지 않는다."""
    if m.final_matched is not None:
        return True
    return m.ai_matched and m.confidence == Confidence.high


def judgeable(c: Customer) -> bool:
    return bool(c.keywords or c.products.strip() or c.words)


def pick(
    run_id: int, customers: list[Customer], max_items: int, item_ids: set[str] | None = None
) -> tuple[list[Target], int]:
    """(보낼 정보, 개수 제한으로 못 보낸 정보 수). item_ids를 주면 그 정보만."""
    ids = [c.customer_id for c in customers if judgeable(c)]
    out: list[Target] = []
    for raw in repo.list_raw(run_id):
        if item_ids is not None and raw.id not in item_ids:
            continue
        sel = repo.get_selection(raw.id)
        if sel is None or sel.final_label is not None:
            continue
        done = {m.customer_id for m in repo.list_matches_for_item(raw.id) if sure(m)}
        open_ids = [i for i in ids if i not in done]
        if not open_ids:
            continue
        cat = sel.final_category or sel.ai_category
        out.append(Target(item_id=raw.id, category=cat, customer_ids=open_ids))
    out.sort(key=lambda t: 0 if t.category in FIRST else 1)
    return out[:max_items], max(0, len(out) - max_items)


def profiles(customers: list[Customer], ids: list[str]) -> list[dict[str, Any]]:
    """고객사 가명 ID + 키워드·품목·담당자 키워드만. 이름·페르소나·제조사는 보내지 않는다."""
    out = []
    for c in customers:
        if c.customer_id not in ids:
            continue
        out.append(
            {
                "customer_id": c.customer_id,
                "keywords": [
                    f"{k.origin_country or '전 국가'}-{k.food_type}" for k in c.keywords[:40]
                ],
                "products": c.products.strip()[:300],
                "words": c.words[:20],
            }
        )
    return out
