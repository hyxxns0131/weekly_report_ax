"""B2-06 재현율·정밀도·항목별 판정·원인 태그·추출 정확성.

계산 규칙 (검증 방안 문서의 골든 데이터셋 방식):
- 비교 대상: config/b2/eval.json categories(지금은 섹션 1: 부적합·검사지시)만.
- 선별 재현율 = 정답 항목 중 우리가 찾은 수 / 정답 항목 수.
  "검토 필요"로 남은 것도 담당자 눈에 보이므로 찾은 것으로 센다(원칙: 누락이 더 위험).
- 선별 정밀도 = 우리가 "관련"으로 고른 것 중 정답에 있는 수 / 우리가 "관련"으로 고른 수.
- 고객사 판단 재현율·정밀도: 찾은 항목끼리만 센다(못 찾은 항목은 선별 점수에서 이미 깎였다).
  공통 안내(common) 항목은 뺀다.
- 추출 정확성: 찾은 항목에서 정답에 값이 있는 칸(원산지·제조사·식품유형·제품명)만 센다.
  EvalResult에 저장 칸이 없어 응답에만 담는다(변경 요청 대상).
"""

from pydantic import BaseModel, Field

from app.b2_mail.evaluate.align import align, config, same_country, same_maker, similar, text_of
from app.b2_mail.evaluate.golden import Golden, GoldenItem
from app.b2_mail.report.section1_unfit import category_of, label_of, matched_ids
from app.core.schema import (
    Category,
    EvalResult,
    Label,
    MatchRule,
    SelectedItem,
    WeeklySelection,
)

# 항목별 판정 (검증 방안 문서 3장 표)
V_OK = "일치"
V_MISS = "일부 누락"
V_EXTRA = "불필요 항목 포함"
V_BOTH = "일부 누락·불필요 항목 포함"
V_NOT_FOUND = "전부 누락"
V_COMMON = "공통 안내(고객사 채점 제외)"

# 원인 태그
T_NOT_COLLECTED = "수집 안 됨"
T_IRRELEVANT = "무관 오분류"
T_REVIEW = "검토 필요로 남음"
T_NO_CUSTOMER = "관련 고객사 없음"
T_NOT_IN_GOLDEN = "정답에 없음"
T_NO_SOURCE_INFO = "원문에 제조국·제조사 없음"
T_FOOD_TYPE = "식품유형 표기 차이"
T_KEYWORD = "키워드 부족"
T_FOOD_TYPE_ONLY = "식품유형만 일치"
T_RULE_EXTRA = "판단 규칙 과다"


class ItemVerdict(BaseModel):
    """정답 항목 1개의 판정 (화면 표 한 줄)."""

    ref: str
    product: str
    matched: str | None  # 짝지은 우리 항목 이름
    our_label: Label | None
    golden_customers: list[str] = Field(default_factory=list)
    our_customers: list[str] = Field(default_factory=list)
    verdict: str
    tags: list[str] = Field(default_factory=list)


class FieldScore(BaseModel):
    field: str
    tp: int = 0  # 맞게 뽑음
    fp: int = 0  # 다르게 뽑음
    fn: int = 0  # 못 뽑음(빈칸) 또는 다르게 뽑음


class EvalOut(EvalResult):
    """EvalResult(저장) + 저장 칸이 없는 상세(응답에만)."""

    items: list[ItemVerdict] = Field(default_factory=list)
    extraction: list[FieldScore] = Field(default_factory=list)
    extract_precision: float | None = None
    extract_recall: float | None = None


def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 3) if b else None


def _food_type_ok(g: GoldenItem, i: SelectedItem) -> bool:
    e = i.extracted
    if not g.food_type or e is None:
        return False
    return any(similar(g.food_type, f) == 1.0 for f in (e.food_type_std, e.food_type_raw) if f)


def _field_checks(g: GoldenItem, i: SelectedItem) -> list[tuple[str, bool | None]]:
    """(칸 이름, 맞음/틀림/None=빈칸). 정답에 값이 없는 칸은 세지 않는다."""
    e = i.extracted
    out: list[tuple[str, bool | None]] = []

    def check(name: str, want: str | None, got: str | None, ok: bool) -> None:
        if want:
            out.append((name, None if not got else ok))

    origin = e.origin_country if e else None
    maker = e.maker if e else None
    food = (e.food_type_std or e.food_type_raw) if e else None
    product = e.product_name_ko if e else None
    check("원산지", g.country, origin, same_country(g.country, origin))
    check("제조사", g.maker, maker, same_maker(g.maker, maker))
    check("식품유형", g.food_type, food, _food_type_ok(g, i))
    check(
        "제품명",
        g.product if g.category == Category.unfit else None,
        product,
        similar(g.product, product) >= config()["product_similarity"],
    )
    return out


def _customer_tags(g: GoldenItem, i: SelectedItem, missing: set[str], extra: set[str]) -> list[str]:
    tags: list[str] = []
    e = i.extracted
    for cid in sorted(missing):
        if e is None or not e.origin_country or not e.maker:
            tags.append(f"{T_NO_SOURCE_INFO}: {cid}")
        elif not _food_type_ok(g, i):
            tags.append(f"{T_FOOD_TYPE}: {cid}")
        else:
            tags.append(f"{T_KEYWORD}: {cid}")
    rules = {m.customer_id: m.rule for m in i.matches}
    for cid in sorted(extra):
        weak = rules.get(cid) in (MatchRule.food_type_only, MatchRule.food_type_parent)
        tags.append(f"{T_FOOD_TYPE_ONLY if weak else T_RULE_EXTRA}: {cid}")
    return tags


def _verdict(missing: set[str], extra: set[str]) -> str:
    if missing and extra:
        return V_BOTH
    if missing:
        return V_MISS
    if extra:
        return V_EXTRA
    return V_OK


def evaluate(run_id: int, golden: Golden, ws: WeeklySelection, elapsed: float) -> EvalOut:
    cats = set(config()["categories"])
    pool = [i for i in ws.items if category_of(i).value in cats]
    gold = [g for g in golden.items if g.category.value in cats]
    pairs = align(gold, pool)

    verdicts: list[ItemVerdict] = []
    missed: list[str] = []
    wrong: list[str] = []
    caught = tp = fp = fn = 0
    fields: dict[str, FieldScore] = {}

    for g in gold:
        item = pairs[g.ref]
        want = set(g.customers)
        if item is None:
            missed.append(f"{g.product} [{T_NOT_COLLECTED}]")
            verdicts.append(
                ItemVerdict(
                    ref=g.ref,
                    product=g.product,
                    matched=None,
                    our_label=None,
                    golden_customers=sorted(want),
                    verdict=V_NOT_FOUND,
                    tags=[T_NOT_COLLECTED],
                )
            )
            continue

        for name, ok in _field_checks(g, item):
            f = fields.setdefault(name, FieldScore(field=name))
            if ok:
                f.tp += 1
            else:
                f.fn += 1
                f.fp += 0 if ok is None else 1

        label = label_of(item)
        ours = set(matched_ids(item))
        base = ItemVerdict(
            ref=g.ref,
            product=g.product,
            matched=text_of(item),
            our_label=label,
            golden_customers=sorted(want),
            our_customers=sorted(ours),
            verdict=V_OK,
        )
        if label == Label.irrelevant:
            missed.append(f"{g.product} [{T_IRRELEVANT}]")
            verdicts.append(
                base.model_copy(update={"verdict": V_NOT_FOUND, "tags": [T_IRRELEVANT]})
            )
            continue
        caught += 1
        review = [T_REVIEW] if label == Label.review_needed else []
        if g.common:
            verdicts.append(base.model_copy(update={"verdict": V_COMMON, "tags": review}))
            continue
        missing, extra = want - ours, ours - want
        tp += len(want & ours)
        fp += len(extra)
        fn += len(missing)
        tags = review + _customer_tags(g, item, missing, extra)
        verdict = _verdict(missing, extra)
        verdicts.append(base.model_copy(update={"verdict": verdict, "tags": tags}))
        if verdict != V_OK:
            wrong.append(
                f"{g.product}: 정답 {sorted(want)} / 우리 {sorted(ours)} → {verdict}"
                + (f" [{', '.join(tags)}]" if tags else "")
            )

    matched_items = {id(i) for i in pairs.values() if i is not None}
    selected = [i for i in pool if label_of(i) == Label.relevant]
    extra_items = [
        f"{text_of(i)} [{T_NOT_IN_GOLDEN if matched_ids(i) else T_NO_CUSTOMER}]"
        for i in selected
        if id(i) not in matched_items
    ]
    hit_selected = sum(1 for i in selected if id(i) in matched_items)

    ftp = sum(f.tp for f in fields.values())
    ffp = sum(f.fp for f in fields.values())
    ffn = sum(f.fn for f in fields.values())
    return EvalOut(
        run_id=run_id,
        golden_week=golden.id,
        selection_recall=_ratio(caught, len(gold)),
        selection_precision=_ratio(hit_selected, len(selected)),
        match_recall=_ratio(tp, tp + fn),
        match_precision=_ratio(tp, tp + fp),
        review_needed_ratio=_ratio(
            sum(1 for i in ws.items if label_of(i) == Label.review_needed), len(ws.items)
        ),
        missed_items=missed,
        extra_items=extra_items,
        wrong_matches=wrong,
        elapsed_sec=round(elapsed, 2),
        items=verdicts,
        extraction=list(fields.values()),
        extract_precision=_ratio(ftp, ftp + ffp),
        extract_recall=_ratio(ftp, ftp + ffn),
    )
