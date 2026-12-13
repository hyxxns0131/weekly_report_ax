"""B1-11 계약 고객사 키워드 제외: 괄호가 든 원본 키워드도 빠져야 한다 (12-13 버그)."""

from app.b1_select.match.customers import Keyword, same_keyword
from app.b1_select.match.manual_customers import ManualInput, excluded_of, lines_text


def _round_trip(orig: list[Keyword]) -> list[Keyword]:
    """[수정]에서 원본 줄을 지웠을 때처럼 제외 칸에 적고 다시 읽는다."""
    return excluded_of(ManualInput(display_name="-", excluded=lines_text(orig)))


def test_parenthesized_original_is_excluded() -> None:
    orig = Keyword(food_type="무착색유리제(가열조리용)")
    got = _round_trip([orig])
    assert len(got) == 1
    assert same_keyword(orig, got[0])


def test_comma_in_material_name_is_excluded() -> None:
    orig = Keyword(food_type="폴리시클로헥산-1,4-디메틸렌테레프탈레이트")
    got = _round_trip([orig])
    assert len(got) == 1
    assert same_keyword(orig, got[0])


def test_plain_and_country_originals_still_excluded() -> None:
    orig = [Keyword(food_type="고무제"), Keyword(food_type="위스키", origin_country="영국")]
    got = _round_trip(orig)
    assert all(any(same_keyword(o, g) for g in got) for o in orig)
    assert len(got) == 2
