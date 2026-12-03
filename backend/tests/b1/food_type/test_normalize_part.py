"""B1-10 식품원료목록 표기 "원료명(부위,상태)" → 원료명 (12-03 커피생두 누락 버그)."""

from app.b1_select.food_type.normalize import normalize_food_type
from app.b1_select.match.customers import Customer, Keyword
from app.b1_select.match.service import judge
from app.core.schema import Confidence, ExtractedInfo, MatchRule


def test_strip_part_state() -> None:
    assert normalize_food_type("커피원두(씨앗,건조)") == "커피원두"
    assert normalize_food_type("그물버섯(자실체,건조)") == "그물버섯"
    assert normalize_food_type("카사바(덩이뿌리,냉동)") == "카사바"
    assert normalize_food_type("앤디브(잎, 신선)") == "앤디브"
    assert normalize_food_type("무(뿌리)") == "무"


def test_keep_name_parentheses() -> None:
    assert normalize_food_type("카레(커리)분") == "카레(커리)분"
    assert normalize_food_type("금속제(불소수지도장)") == "금속제(불소수지도장)"
    assert normalize_food_type("무착색유리제(가열조리용)") == "무착색유리제(가열조리용)"
    assert normalize_food_type("농산물 (9품목)") == "농산물 (9품목)"


def test_green_coffee_matches_customer_keyword() -> None:
    c = Customer(
        customer_id="C9",
        display_name="가상사",
        keywords=[Keyword(origin_country=None, food_type="커피원두")],
    )
    raw = "커피원두(씨앗,건조)"
    info = ExtractedInfo(item_id="x", origin_country="온두라스", food_type_raw=raw)
    [m] = judge(info, [c])
    assert m.rule == MatchRule.origin_food_type
    assert m.confidence == Confidence.high
