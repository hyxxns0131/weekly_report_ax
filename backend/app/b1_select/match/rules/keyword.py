"""B1-11 규칙 6: 담당자가 고객사에 더한 키워드(Customer.words)가 제품명·식품유형·본문에 나오면 연결.

2026-12-02 미팅: AI가 못 찾은 고객사 제품을 담당자가 키워드로 더한다.
다른 규칙이 하나도 맞지 않을 때만 보고, 결과는 항상 "검토 필요"(medium)다.
흔한 단어가 엉뚱한 공지에 걸릴 수 있어서다. MatchRule에 키워드 값이 없어 food_type_only로 두고,
근거 문장 "담당자 키워드 '…' 일치"로 화면에서 구분한다 (KHS에 MatchRule.keyword 추가 요청).
"""

import re

from app.b1_select.match import reason
from app.b1_select.match.customers import Customer
from app.core.schema import Confidence, CustomerMatch, ExtractedInfo, MatchRule

MIN_LEN = 2  # 한 글자 키워드는 너무 많이 걸려서 보지 않는다


def _norm(s: str) -> str:
    """띄어쓰기·가운뎃점(·ㆍ.)을 빼고 비교한다: "과·채주스" = "과.채주스" = "과채주스" (12-07)."""
    return re.sub(r"[\s·ㆍ・.]+", "", s).casefold()


def apply(info: ExtractedInfo, customer: Customer, text: str = "") -> CustomerMatch | None:
    places = [
        ("제품명", info.product_name_ko),
        ("제품명", info.product_name_en),
        ("식품유형", info.food_type_raw),
        ("식품유형", info.food_type_std),
        ("본문", text),
    ]
    for word in customer.words:
        key = _norm(word)
        if len(key) < MIN_LEN:
            continue
        where = next((p for p, v in places if v and key in _norm(v)), None)
        if where:
            return CustomerMatch(
                item_id=info.item_id,
                customer_id=customer.customer_id,
                ai_matched=True,
                rule=MatchRule.food_type_only,
                confidence=Confidence.medium,
                reason=reason.keyword_reason(word, where, customer.display_name),
            )
    return None
