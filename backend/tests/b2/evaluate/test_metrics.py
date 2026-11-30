"""B2-06 지표·항목별 판정·원인 태그·추출 정확성."""

from app.b2_mail.evaluate import golden, metrics
from app.b2_mail.evaluate.metrics import evaluate
from app.core.config import REPO_ROOT
from app.core.schema import WeeklySelection
from tests.b2.evaluate.helpers import g, gold, item, week


def _demo() -> WeeklySelection:
    path = REPO_ROOT / "samples" / "b1_output" / "demo_week.json"
    return WeeklySelection.model_validate_json(path.read_text(encoding="utf-8"))


def test_virtual_golden_against_demo_week() -> None:
    gd = golden.find("2026-11w4-virtual")
    assert gd is not None and gd.virtual
    r = evaluate(1, gd, _demo(), 0.5)
    # 정답 5건 중 4건 찾음(크랜베리 수집 안 됨). 관련 6건 중 4건이 정답(연어·레드와인 과다)
    assert r.selection_recall == 0.8
    assert r.selection_precision == 0.667
    # 공통 안내(김장재료)는 고객사 채점에서 빠지고, 새우의 B사(C002)만 과다
    assert r.match_recall == 1.0
    assert r.match_precision == 0.8
    assert r.missed_items == ["크랜베리열매추출물 분말 [수집 안 됨]"]
    assert "냉동 연어 필렛 [관련 고객사 없음]" in r.extra_items
    assert "샘플 레드와인 [정답에 없음]" in r.extra_items
    verdicts = {v.ref: v.verdict for v in r.items}
    assert verdicts == {
        "g1": metrics.V_EXTRA,
        "g2": metrics.V_OK,
        "g3": metrics.V_OK,
        "g4": metrics.V_NOT_FOUND,
        "g5": metrics.V_COMMON,
    }
    shrimp = next(v for v in r.items if v.ref == "g1")
    assert shrimp.tags == [f"{metrics.T_FOOD_TYPE_ONLY}: C002"]
    assert r.wrong_matches and "불필요 항목 포함" in r.wrong_matches[0]


def test_review_needed_counts_as_caught_but_is_tagged() -> None:
    gd = gold(g("g1", "쌀과자", country="베트남", customers=["C002"]))
    ws = week([item("a", label="review_needed", product="쌀과자", country="베트남")])
    r = evaluate(1, gd, ws, 0)
    assert r.selection_recall == 1.0
    assert r.selection_precision is None  # "관련"으로 고른 것이 없음
    assert r.review_needed_ratio == 1.0
    v = r.items[0]
    assert v.verdict == metrics.V_MISS
    assert metrics.T_REVIEW in v.tags


def test_irrelevant_is_missed_and_not_scored_for_customers() -> None:
    gd = gold(g("g1", "쌀과자", customers=["C002"]))
    ws = week([item("a", label="irrelevant", product="쌀과자", matches=[("C002", "maker")])])
    r = evaluate(1, gd, ws, 0)
    assert r.missed_items == ["쌀과자 [무관 오분류]"]
    assert r.selection_recall == 0.0
    assert r.match_recall is None  # 선별에서 이미 깎였으므로 고객사 점수에 다시 넣지 않는다


def test_missing_customer_cause_tags() -> None:
    gd = gold(
        g("g1", "쌀과자", country="베트남", food_type="쌀과자", customers=["C002"]),
        g("g2", "레드와인", country="프랑스", food_type="과실주", customers=["C001"]),
        g("g3", "냉동연어", country="칠레", food_type="냉동연어", customers=["C001"]),
    )
    ws = week(
        [
            # 회수·판매중지 자료처럼 제조국·제조사가 없다
            item("a", product="쌀과자", food_type="쌀과자"),
            # 식품유형 표기가 다르다
            item("b", product="레드와인", country="프랑스", maker="Z", food_type="와인류"),
            # 정보는 다 맞는데 키워드가 없다
            item("c", product="냉동연어", country="칠레", maker="V Co", food_type="냉동연어"),
        ]
    )
    tags = {v.ref: v.tags for v in evaluate(1, gd, ws, 0).items}
    assert tags["g1"] == [f"{metrics.T_NO_SOURCE_INFO}: C002"]
    assert tags["g2"] == [f"{metrics.T_FOOD_TYPE}: C001"]
    assert tags["g3"] == [f"{metrics.T_KEYWORD}: C001"]


def test_extra_customer_rule_tags() -> None:
    gd = gold(g("g1", "쌀과자", customers=[]))
    ws = week(
        [item("a", product="쌀과자", matches=[("C001", "food_type_only"), ("C002", "maker")])]
    )
    v = evaluate(1, gd, ws, 0).items[0]
    assert v.verdict == metrics.V_EXTRA
    assert v.tags == [f"{metrics.T_FOOD_TYPE_ONLY}: C001", f"{metrics.T_RULE_EXTRA}: C002"]


def test_extraction_scores() -> None:
    gd = gold(
        g("g1", "쌀과자", country="베트남", maker="Gasang Bakery W", food_type="쌀과자"),
    )
    # 원산지 맞음, 제조사 빈칸, 식품유형 틀림, 제품명 맞음
    ws = week([item("a", product="바삭 쌀과자", country="Vietnam", food_type="빵류")])
    r = evaluate(1, gd, ws, 0)
    by = {f.field: f for f in r.extraction}
    assert (by["원산지"].tp, by["원산지"].fp, by["원산지"].fn) == (1, 0, 0)
    assert (by["제조사"].tp, by["제조사"].fp, by["제조사"].fn) == (0, 0, 1)
    assert (by["식품유형"].tp, by["식품유형"].fp, by["식품유형"].fn) == (0, 1, 1)
    assert by["제품명"].tp == 1
    assert r.extract_precision == 0.667  # 2 / (2 + 1)
    assert r.extract_recall == 0.5  # 2 / (2 + 2)


def test_other_sections_are_not_compared() -> None:
    gd = gold(g("g1", "쌀과자"))
    ws = week(
        [
            item("a", product="쌀과자"),
            item("law", category="law_change", title="[가상] 고시 개정"),
        ]
    )
    r = evaluate(1, gd, ws, 0)
    assert r.selection_precision == 1.0  # 법령 항목은 과다로 세지 않는다
    assert r.extra_items == []


def test_empty_week_has_no_crash() -> None:
    r = evaluate(1, gold(g("g1", "쌀과자", customers=["C001"])), week([]), 0)
    assert r.selection_recall == 0.0
    assert r.selection_precision is None
    assert r.review_needed_ratio is None
