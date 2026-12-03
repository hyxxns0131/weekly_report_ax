"""B1-11 검역 이력 CI 통화 → 원산지, 원산지만 다르면 "검토 필요: 원산지 다름" (가상 데이터만)."""

from app.b1_select.match import history
from app.b1_select.match.customers import Customer, Keyword
from app.b1_select.match.service import judge
from app.core.schema import Confidence, ExtractedInfo, MatchRule

DECL = ["0", "제조사", "CI 통화", "CI 통화 환율", "재질 (재질 코드명으로 작성)"]
PERF = ["제조사", "재질 구분", "제품명"]


def _book() -> dict[str, list[dict[int, str]]]:
    def rows(table: list[list[str]]) -> list[dict[int, str]]:
        return [{i: v for i, v in enumerate(r) if v} for r in table]

    return {
        "가상D": rows(
            [
                DECL,
                ["0", "Virtual Curry Co. (JP000000001)", "JPY", "9.20", "카레"],
                ["0", "Virtual Wine SRL (IT000000002)", "EUR", "1590.20", "과실주"],
                ["0", "Virtual Spice Ltd.", "CNY (중국 엔화)", "203.94", "고춧가루"],
            ]
        ),
        "가상D 실적DB": rows(
            [
                PERF,
                ["Virtual Curry Co. (JP000000001)", "카레", "가상 카레"],
                ["Virtual Wine SRL (IT000000002)", "과실주", "가상 와인"],
                ["Virtual Spice Ltd.", "고춧가루", "가상 고춧가루"],
                ["Virtual Unknown Ltd.", "향미유", "가상 향미유"],
            ]
        ),
    }


def test_currency_country() -> None:
    assert history.currency_country("JPY") == "일본"
    assert history.currency_country("CNY (중국 엔화)") == "중국"
    assert history.currency_country("EUR") is None  # 유로존 여러 나라
    assert history.currency_country("USD") is None
    assert history.currency_country("") is None


def test_keywords_get_origin_from_currency() -> None:
    [c] = history.from_workbook(_book(), {})  # type: ignore[arg-type]
    by_food = {k.food_type: k.origin_country for k in c.keywords}
    assert by_food["카레"] == "일본"
    assert by_food["고춧가루"] == "중국"
    assert by_food["과실주"] is None  # EUR → 전 국가
    assert by_food["향미유"] is None  # 신고 탭에 없는 제조사 → 전 국가


def _cust() -> Customer:
    return Customer(
        customer_id="C9",
        display_name="가상D",
        keywords=[Keyword(origin_country="일본", food_type="카레")],
    )


def test_same_origin_is_high() -> None:
    info = ExtractedInfo(item_id="x", origin_country="일본", food_type_std="카레")
    [m] = judge(info, [_cust()])
    assert m.rule == MatchRule.origin_food_type
    assert m.confidence == Confidence.high


def test_different_origin_is_review_needed() -> None:
    info = ExtractedInfo(item_id="x", origin_country="중국", food_type_std="카레")
    [m] = judge(info, [_cust()])
    assert m.rule == MatchRule.food_type_only
    assert m.confidence == Confidence.medium
    assert "검토 필요: 원산지 다름" in m.reason
    assert "'중국' ↔ 가상D '일본'" in m.reason
    assert m.reason.startswith("식품유형 '카레'")  # 화면(WhyLine)이 첫 따옴표를 식품유형으로 읽음


def test_no_item_origin_keeps_old_reason() -> None:
    info = ExtractedInfo(item_id="x", food_type_std="카레")
    [m] = judge(info, [_cust()])
    assert "원산지 정보 없음" in m.reason
