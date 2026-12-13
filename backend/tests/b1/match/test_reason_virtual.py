"""B1-11 근거 문장(키워드에 원산지가 없으면 "원산지 일치"라고 쓰지 않기) + 가상 표시."""

from app.b1_select.match import drive_customers
from app.b1_select.match.customers import Customer, Keyword, load_samples
from app.b1_select.match.service import judge
from app.core.schema import ExtractedInfo, MatchRule
from app.core.storage.drive import DriveFile


def _c(origin: str | None, food: str) -> Customer:
    return Customer(
        customer_id="C9",
        display_name="가상사",
        keywords=[Keyword(origin_country=origin, food_type=food)],
    )


def test_exact_match_without_keyword_origin_does_not_claim_origin() -> None:
    info = ExtractedInfo(item_id="x", origin_country="중국", food_type_std="폴리프로필렌")
    [m] = judge(info, [_c(None, "폴리프로필렌")])
    assert m.rule == MatchRule.origin_food_type
    assert "원산지" not in m.reason.split("(")[0]  # "원산지 '중국' 일치"라고 쓰지 않는다
    # 폴리프로필렌은 기구·용기 재질 → "재질"로 쓴다 (12-04)
    assert m.reason.startswith("재질 '폴리프로필렌' 일치") and "원산지 구분 없음" in m.reason


def test_exact_match_with_keyword_origin_names_country() -> None:
    info = ExtractedInfo(item_id="x", origin_country="중국", food_type_std="냉동새우")
    [m] = judge(info, [_c("중국", "냉동새우")])
    assert m.reason.startswith("원산지 '중국' + 식품유형 '냉동새우' 일치")


def test_parent_reason_shows_both_sides() -> None:
    info = ExtractedInfo(item_id="x", origin_country="노르웨이", food_type_std="상어냉동")
    [m] = judge(info, [_c(None, "상어")])
    assert m.rule == MatchRule.food_type_parent
    assert "항목 '상어냉동' ↔ 가상사 '상어'" in m.reason
    assert not m.reason.startswith("원산지")


def test_virtual_marks() -> None:
    assert all(c.virtual for c in load_samples())
    f = DriveFile(
        id="1", name="검역 이력 (가상 시연용).xlsx", mime_type="x", modified_time="", path="x"
    )
    marked = drive_customers._mark([_c(None, "과자")], f)
    assert marked[0].virtual
    real = DriveFile(
        id="2", name="검역 이력 (공유본).xlsx", mime_type="x", modified_time="", path="x"
    )
    assert not drive_customers._mark([_c(None, "과자")], real)[0].virtual
