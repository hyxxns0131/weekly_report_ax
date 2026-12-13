"""B1-11 고객사 페르소나 한 줄 (화면 표시용). 고객사·제품은 가상이다."""

from app.b1_select.match import history
from app.b1_select.match.customers import Customer, Keyword
from app.b1_select.match.persona import describe, product_words


def _c(*foods: str) -> Customer:
    return Customer(
        customer_id="H000001",
        display_name="가상 고객사",
        keywords=[Keyword(food_type=f) for f in foods],
    )


def test_container_uses_product_names() -> None:
    names = ["가상 전기밥솥(MODEL-1)", "전기밥솥 부분품", "가상 에어프라이어 2L", "POT SET"]
    assert product_words(names) == ["전기밥솥", "에어프라이어"]
    assert describe(_c("폴리프로필렌", "금속제"), names) == "(전기밥솥·에어프라이어) 용기 회사"


def test_container_without_product_names_uses_materials() -> None:
    assert describe(_c("고무제", "스테인레스")) == "(고무제·스테인레스) 용기 회사"
    assert product_words(["CARBON STEEL WOK", "(제품명 없음)"]) == ["웍"]


def test_food_uses_common_group() -> None:
    assert describe(_c("과실주", "위스키", "혼합음료")) == "(과실주·위스키) 주류 회사"
    assert describe(_c("카레", "고춧가루")) == "(카레·고춧가루) 식품 회사"
    assert describe(_c()) == ""


def test_workbook_sets_persona_from_product_column() -> None:
    header = {0: "제조사", 1: "재질 구분", 2: "제품명"}
    rows = [
        header,
        {0: "GASANG CO (CN000000001)", 1: "폴리프로필렌", 2: "가상 전기밥솥 내솥"},
        {0: "GASANG CO (CN000000001)", 1: "고무제", 2: "가상 전기밥솥 패킹"},
    ]
    (c,) = history.from_workbook({"가상기업 실적DB": rows}, {})
    assert c.persona.startswith("(전기밥솥") and c.persona.endswith("용기 회사")
