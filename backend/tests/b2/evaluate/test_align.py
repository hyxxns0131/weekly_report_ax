"""B2-06 항목 맞추기: 표기가 달라도 같은 항목을 찾고, 다른 항목은 섞지 않는다."""

from app.b2_mail.evaluate.align import align, norm, same_country, same_maker, similar
from tests.b2.evaluate.helpers import g, item


def test_norm_drops_tags_spaces_and_company_suffix() -> None:
    assert norm("[가상] 손질 냉동새우살") == "손질냉동새우살"
    assert norm("Ocean Foods Co., Ltd.", company=True) == norm("OCEAN FOODS", company=True)


def test_country_aliases() -> None:
    assert same_country("영국", "Scotland")
    assert same_country("미국", "USA")
    assert not same_country("중국", "베트남")
    assert not same_country(None, "중국")


def test_similar_product_names() -> None:
    # 실제 메일 표기("냉동흰다리새우살")와 추출 표기("손질 냉동새우살")가 달라도 비슷하다고 본다
    assert similar("냉동흰다리새우살", "손질 냉동새우살") >= 0.6
    assert similar("쌀과자", "[가상] 바삭 쌀과자") == 1.0
    assert similar("쌀과자", "냉동연어") < 0.6


def test_same_maker_needs_enough_letters() -> None:
    assert same_maker("Gasang Distillery X Ltd.", "GASANG DISTILLERY X")
    assert not same_maker("A", "A Foods")


def test_maker_match_even_if_product_name_differs() -> None:
    gold = [g("g1", "스카치위스키 12년", maker="Gasang Distillery X", country="영국")]
    ours = [item("w", product="싱글몰트 12YO", maker="Gasang Distillery X Ltd.", country="영국")]
    assert align(gold, ours)["g1"] is ours[0]


def test_country_conflict_blocks_match() -> None:
    gold = [g("g1", "쌀과자", country="베트남")]
    ours = [item("x", product="쌀과자", country="태국")]
    assert align(gold, ours)["g1"] is None


def test_category_must_match() -> None:
    gold = [g("g1", "김장재료 통관검사 강화", category="inspection_order")]
    ours = [item("x", product="김장재료 통관검사 강화", category="unfit")]
    assert align(gold, ours)["g1"] is None


def test_one_item_pairs_once_best_score_first() -> None:
    gold = [
        g("g1", "냉동새우살", maker="Ocean Foods"),
        g("g2", "냉동새우살"),
    ]
    a = item("a", product="냉동새우살", maker="Ocean Foods Co., Ltd.")
    pairs = align(gold, [a])
    assert pairs["g1"] is a  # 제조사까지 같은 쪽이 먼저
    assert pairs["g2"] is None
