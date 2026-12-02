"""B1-11 규칙 4: 원산지 일치(키워드에 원산지가 없으면 전 국가) + 상위 식품유형만 일치 → medium.

상위 분류는 food_type/hierarchy.py(I2510 품목유형코드)로 본다. 한쪽이 다른 쪽의 상위이거나
(상어냉동 ↔ 상어) 같은 상위를 공유하면(위스키 ↔ 과실주 → 주류) 일치로 본다.
"""

from app.b1_select.food_type.country import normalize_country
from app.b1_select.food_type.hierarchy import common_group
from app.b1_select.food_type.normalize import normalize_food_type
from app.b1_select.match import reason
from app.b1_select.match.customers import Customer
from app.core.schema import Confidence, CustomerMatch, ExtractedInfo, MatchRule


def apply(info: ExtractedInfo, customer: Customer) -> CustomerMatch | None:
    food = normalize_food_type(info.food_type_std or info.food_type_raw)
    country = normalize_country(info.origin_country)
    if not (food and country):
        return None
    for k in customer.keywords:
        # 원산지 없는 키워드(None = 전 국가, 예: 용기 재질)는 3번 규칙과 같이 모든 나라에 맞춘다
        same_country = k.origin_country is None or k.origin_country == country
        parent = common_group(food, k.food_type) if same_country else None
        if parent:
            return CustomerMatch(
                item_id=info.item_id,
                customer_id=customer.customer_id,
                ai_matched=True,
                rule=MatchRule.food_type_parent,
                confidence=Confidence.medium,
                reason=reason.parent_reason(
                    country if k.origin_country else None,
                    parent,
                    food,
                    k.food_type,
                    customer.display_name,
                ),
            )
    return None
