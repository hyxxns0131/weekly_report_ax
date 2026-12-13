"""B1-11 규칙 5: 식품유형만 일치 → medium(검토 필요).

원산지가 있는 항목인데 고객사 키워드 원산지와 다르면 근거를 "검토 필요: 원산지 다름"으로 쓴다
(12-02 미팅. 키워드 원산지는 담당자가 고객사 등록에 직접 넣은 것만 쓴다.
12-09 미팅에서 결제 통화로 원산지를 추정하던 것은 뺐다, match/history.py).

법령·정책 항목은 원산지·식품유형 칸이 없으므로
본문에 나온 식품유형 단어로 같은 규칙을 쓴다(apply_text).
사전에 없는 담당자 키워드(예: 당류)는 본문에 글자 그대로 있으면 맞추고,
키워드의 상위 유형이 본문에 있어도 맞춘다(예: 키워드 물엿 + 본문 당류, 12-09).
"""

from app.b1_select.food_type.country import normalize_country
from app.b1_select.food_type.hierarchy import DEMO_LEVEL, ancestors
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


KEYWORD_MIN = 2  # 한 글자 키워드(예: 차)는 본문 어디에나 나와 글자 그대로는 맞추지 않는다


def apply_text(item_id: str, text: str, customer: Customer) -> CustomerMatch | None:
    wanted = {k.food_type for k in customer.keywords if k.food_type}
    word = next((f for f in find_food_types(text) if f in wanted), None)
    if word is None:
        # 12-09: 식품유형 사전에 없는 담당자 키워드(예: 당류)도 본문에 글자 그대로 있으면 후보로
        plain = text.replace(" ", "")
        word = next(
            (w for w in sorted(wanted) if len(w) >= KEYWORD_MIN and w.replace(" ", "") in plain),
            None,
        )
    if word is None:
        return _parent_in_text(item_id, plain, wanted, customer)
    return CustomerMatch(
        item_id=item_id,
        customer_id=customer.customer_id,
        ai_matched=True,
        rule=MatchRule.food_type_only,
        confidence=Confidence.medium,
        reason=reason.body_food_type_reason(word, customer.display_name),
    )


def _parent_in_text(
    item_id: str, plain: str, wanted: set[str], customer: Customer
) -> CustomerMatch | None:
    """12-09: 키워드의 상위 유형(식품안전나라 품목유형표 3단계 이상)이 본문에 있으면 후보.
    예: 고객사 키워드 '물엿' + 법령 본문 '당류' → 당류에 물엿이 들어 있어 검토 필요로 묶는다."""
    for kw in sorted(wanted):
        ups = ancestors(kw)
        # 데모 표 상위(농산물·주류 등)는 너무 넓어 본문 검색에 쓰지 않는다. 구체적인 상위부터 본다
        for parent in sorted((u for u in ups if ups[u] < DEMO_LEVEL), key=lambda u: -ups[u]):
            if len(parent) >= KEYWORD_MIN and parent.replace(" ", "") in plain:
                return CustomerMatch(
                    item_id=item_id,
                    customer_id=customer.customer_id,
                    ai_matched=True,
                    rule=MatchRule.food_type_parent,
                    confidence=Confidence.medium,
                    reason=reason.body_parent_reason(parent, kw, customer.display_name),
                )
    return None
