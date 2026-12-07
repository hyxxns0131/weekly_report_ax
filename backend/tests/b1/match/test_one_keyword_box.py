"""B1-11 키워드 칸 하나 (12-07): 제품명·재질·식품유형을 한 칸에 넣어도 각각 맞게 잡힌다.

고객사·제품은 모두 가상이다.
"""

from app.b1_select.match import service
from app.b1_select.match.manual_customers import ManualCustomer, _to_customer, terms
from app.core.schema import Category, Confidence, ExtractedInfo

ONE_BOX = "가상 로봇 완구\n폴리프로필렌, 장난감\n주류(과실주, 위스키)"


def _customer(**kw: object) -> ManualCustomer:
    return ManualCustomer(customer_id="M001", display_name="가상 E사", **kw)  # type: ignore[arg-type]


def _judge(c: ManualCustomer, **info: str) -> list[tuple[Confidence, str]]:
    item = ExtractedInfo(item_id="x", **info)
    text = " ".join(info.values())
    return [
        (m.confidence, m.reason)
        for m in service.judge(item, [_to_customer(c)], Category.unfit, text)
    ]


def test_terms_split_groups_and_commas() -> None:
    assert terms(ONE_BOX) == [
        "가상 로봇 완구",
        "폴리프로필렌",
        "장난감",
        "주류",
        "과실주",
        "위스키",
    ]


def test_product_name_keyword_is_review_needed() -> None:
    [(conf, why)] = _judge(_customer(products=ONE_BOX), product_name_ko="가상 로봇 완구 세트")
    assert conf == Confidence.medium and "담당자 키워드 '가상 로봇 완구'" in why


def test_food_type_and_material_keywords_match_as_types() -> None:
    c = _customer(products=ONE_BOX)
    [(conf, why)] = _judge(
        c, product_name_ko="싱글몰트", food_type_raw="위스키", origin_country="영국"
    )
    assert conf == Confidence.high and "식품유형 '위스키'" in why
    [(conf, why)] = _judge(
        c, product_name_ko="밀폐용기", food_type_raw="폴리프로필렌", origin_country="중국"
    )
    assert conf == Confidence.high and "재질 '폴리프로필렌'" in why


def test_old_split_fields_still_work_as_one_box() -> None:
    """예전에 품목·식품유형·키워드 칸을 나눠 저장한 등록도 같은 결과."""
    old = _customer(products="주류(위스키)", food_types=["폴리프로필렌"], words=["가상 로봇 완구"])
    assert _judge(old, product_name_ko="가상 로봇 완구")[0][0] == Confidence.medium
    assert _judge(old, food_type_raw="위스키", origin_country="영국")[0][0] == Confidence.high
    assert _judge(old, food_type_raw="폴리프로필렌", origin_country="중국")[0][0] == Confidence.high
    assert _judge(old, product_name_ko="고추장", food_type_raw="고추장") == []
