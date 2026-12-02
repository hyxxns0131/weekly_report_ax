"""B1-11 규칙 3-1: 화면에서 입력한 품목과 비교 (2026-12 기업 피드백).

규칙 3(식품유형 정확히 일치) 다음, 규칙 4(상위 분류) 앞에 본다.
화면에서 입력한 품목(Customer.products)에만 적용하고, 원산지는 보지 않는다.
계약 고객사에 덧붙인 품목도 같다(드라이브 키워드에는 적용하지 않음).
- 항목 식품유형이 입력 품목의 아래에 있으면 → high (예: 품목 "주류" ↔ 항목 "위스키")
- 입력한 상위 품목만 맞으면 → medium, 검토 필요 (예: "주류(과실주, 위스키)" ↔ 항목 "맥주")
MatchRule은 공통 스키마(KHS 고정)라 새 값을 만들지 않는다.
각각 origin_food_type·food_type_parent로 남긴다.
"""

from app.b1_select.food_type.hierarchy import ancestors
from app.b1_select.food_type.normalize import normalize_food_type
from app.b1_select.match import manual_customers, reason
from app.b1_select.match.customers import Customer
from app.core.schema import Confidence, CustomerMatch, ExtractedInfo, MatchRule


def apply(info: ExtractedInfo, customer: Customer) -> CustomerMatch | None:
    food = normalize_food_type(info.food_type_std or info.food_type_raw)
    if not (customer.products and food):
        return None  # 드라이브·샘플 키워드는 원산지를 따지는 기존 규칙(3·4·5번)만 본다
    keywords = manual_customers.parse_products(customer.products)
    up = ancestors(food)
    for k in keywords:
        if k.food_type in up:
            return CustomerMatch(
                item_id=info.item_id,
                customer_id=customer.customer_id,
                ai_matched=True,
                rule=MatchRule.origin_food_type,
                confidence=Confidence.high,
                reason=reason.product_under_reason(food, k.food_type, customer.display_name),
            )
    for k in keywords:
        if k.group and (k.group == food or k.group in up):
            subs = ", ".join(x.food_type for x in keywords if x.group == k.group)
            return CustomerMatch(
                item_id=info.item_id,
                customer_id=customer.customer_id,
                ai_matched=True,
                rule=MatchRule.food_type_parent,
                confidence=Confidence.medium,
                reason=reason.product_group_reason(food, k.group, subs, customer.display_name),
            )
    return None
