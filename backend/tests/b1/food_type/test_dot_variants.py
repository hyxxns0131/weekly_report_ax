"""B1-10 가운뎃점 표기 차이 (12-07).

식품공전은 "과·채주스", 정보마루·I2510 분류표는 "과.채주스", 담당자는 "과채주스"로도 쓴다.
고객사는 가상이다.
"""

from app.b1_select.food_type.hierarchy import ancestors
from app.b1_select.food_type.normalize import normalize_food_type
from app.b1_select.match import service
from app.b1_select.match.customers import Customer, Keyword
from app.core.schema import Confidence, ExtractedInfo


def test_dot_variants_become_table_name() -> None:
    for w in ("과.채주스", "과·채주스", "과ㆍ채주스", "과채주스"):
        assert normalize_food_type(w) == "과.채주스"
    assert "음료류" in ancestors(normalize_food_type("과·채주스"))


def test_other_names_unchanged() -> None:
    assert normalize_food_type("위스키") == "위스키"
    assert normalize_food_type("커피원두(씨앗,건조)") == "커피원두"
    assert normalize_food_type("가상 로봇 완구") == "가상 로봇 완구"


def test_customer_keyword_with_middle_dot_matches_unfit_item() -> None:
    a = Customer(
        customer_id="C001",
        display_name="A사",
        keywords=[Keyword(food_type=normalize_food_type("과·채주스") or "")],
    )
    item = ExtractedInfo(item_id="x", food_type_raw="과.채주스", origin_country="미국")
    [m] = service.judge(item, [a])
    assert m.confidence == Confidence.high


def test_text_keyword_ignores_dots() -> None:
    a = Customer(customer_id="C001", display_name="A사", words=["과·채음료"])
    item = ExtractedInfo(item_id="x", product_name_ko="가상 과.채음료 500ml")
    [m] = service.judge(item, [a])
    assert "담당자 키워드" in m.reason
