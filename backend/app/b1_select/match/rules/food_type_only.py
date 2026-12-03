"""B1-11 규칙 5: 식품유형만 일치 → medium(검토 필요).

원산지가 있는 항목인데 고객사 키워드 원산지와 다르면 근거를 "검토 필요: 원산지 다름"으로 쓴다
(12-02 미팅. 키워드 원산지는 검역 이력의 CI 통화에서, match/history.py).

법령·정책 항목은 원산지·식품유형 칸이 없으므로
본문에 나온 식품유형 단어로 같은 규칙을 쓴다(apply_text).
"""

from app.b1_select.food_type.country import normalize_country
from app.b1_select.food_type.normalize import find_food_types, normalize_food_type
from app.b1_select.match import reason
from app.b1_select.match.customers import Customer
from app.core.schema import Confidence, CustomerMatch, ExtractedInfo, MatchRule


def apply(info: ExtractedInfo, customer: Customer) -> CustomerMatch | None:
    food = normalize_food_type(info.food_type_std or info.food_type_raw)
    if not food:
        return None
    same = [k for k in customer.keywords if k.food_type == food]
    if not same:
        return None
    country = normalize_country(info.origin_country)
    theirs = [k.origin_country for k in same if k.origin_country]
    if country and theirs and country not in theirs:
        # 3번 규칙(원산지+식품유형)에서 빠진 경우 = 식품유형은 같은데 원산지만 다름
        text = reason.origin_diff_reason(food, country, theirs, customer.display_name)
    else:
        text = reason.food_type_only_reason(
            food, customer.display_name, origin_known=bool(info.origin_country)
        )
    return CustomerMatch(
        item_id=info.item_id,
        customer_id=customer.customer_id,
        ai_matched=True,
        rule=MatchRule.food_type_only,
        confidence=Confidence.medium,
        reason=text,
    )


def apply_text(item_id: str, text: str, customer: Customer) -> CustomerMatch | None:
    wanted = {k.food_type for k in customer.keywords}
    word = next((f for f in find_food_types(text) if f in wanted), None)
    if word is None:
        return None
    return CustomerMatch(
        item_id=item_id,
        customer_id=customer.customer_id,
        ai_matched=True,
        rule=MatchRule.food_type_only,
        confidence=Confidence.medium,
        reason=reason.body_food_type_reason(word, customer.display_name),
    )
