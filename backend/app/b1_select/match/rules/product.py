"""B1-11 규칙 3-1: 화면에서 입력한 품목과 비교 (2026-12 기업 피드백).

규칙 3(식품유형 정확히 일치) 다음, 규칙 4(상위 분류) 앞에 본다.
화면 입력 화주(Customer.manual)에만 적용하고, 원산지는 보지 않는다.
- 항목 식품유형이 입력 품목의 아래에 있으면 → high (예: 품목 "주류" ↔ 항목 "위스키")
- 입력한 상위 품목만 맞으면 → medium, 검토 필요 (예: "주류(과실주, 위스키)" ↔ 항목 "맥주")
MatchRule은 공통 스키마(KHS 고정)라 새 값을 만들지 않는다.
각각 origin_food_type·food_type_parent로 남긴다.
"""

from app.b1_select.food_type.hierarchy import ancestors
from app.b1_select.food_type.normalize import normalize_food_type
from app.b1_select.match import reason
from app.b1_select.match.customers import Customer
from app.core.schema import Confidence, CustomerMatch, ExtractedInfo, MatchRule


def apply(info: ExtractedInfo, customer: Customer) -> CustomerMatch | None:
    food = normalize_food_type(info.food_type_std or info.food_type_raw)
    if not (customer.manual and food):
        return None  # 드라이브·샘플 고객사는 원산지를 따지는 기존 규칙(3·4·5번)만 본다
    up = ancestors(food)
    for k in customer.keywords:
        if k.food_type in up:
            return CustomerMatch(
                item_id=info.item_id,
                customer_id=customer.customer_id,
                ai_matched=True,
                rule=MatchRule.origin_food_type,
                confidence=Confidence.high,
                reason=reason.product_under_reason(food, k.food_type, customer.display_name),
            )
    for k in customer.keywords:
        if k.group and (k.group == food or k.group in up):
            subs = ", ".join(x.food_type for x in customer.keywords if x.group == k.group)
            return CustomerMatch(
                item_id=info.item_id,
                customer_id=customer.customer_id,
                ai_matched=True,
                rule=MatchRule.food_type_parent,
                confidence=Confidence.medium,
                reason=reason.product_group_reason(food, k.group, subs, customer.display_name),
            )
    return None
