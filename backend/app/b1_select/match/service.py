"""B1-11 관련 고객사 판단. 규칙 순서대로 보고 처음 맞는 규칙 하나를 쓴다 (RULES.md 11-2).

순서: maker → hs_code → origin_food_type → product(화면 입력 품목) → food_type_parent
→ food_type_only → keyword(담당자 키워드, 항상 검토 필요).
config/b1/match.json의 disabled_rules로 maker·hs_code를 끌 수 있다.
- HS 코드는 원문에 있을 때만 본다(추정하지 않는다).
- 식품유형이 비어 있으면 식품유형 규칙(3~5)은 건너뛴다. 원산지만 비어 있으면 5번(식품유형만
  일치, medium)만 본다. 항목 선별은 바꾸지 않는다.
- 법령·정책 항목(law_change, policy_news)은 본문의 식품유형 단어로 food_type_only(medium)를 단다.
재실행 때 담당자가 정한 final_matched는 덮어쓰지 않는다 (AGENTS.md 0-5).
"""

import json
from collections.abc import Callable

from app.b1_select.match.customers import Customer, load_customers, load_error
from app.b1_select.match.rules import (
    food_type_only,
    food_type_parent,
    hs_code,
    keyword,
    maker,
    origin_food_type,
    product,
)
from app.core.config import REPO_ROOT
from app.core.schema import Category, Confidence, CustomerMatch, ExtractedInfo
from app.core.storage import repo

MATCH_JSON = REPO_ROOT / "backend" / "config" / "b1" / "match.json"

Rule = Callable[[ExtractedInfo, Customer], CustomerMatch | None]
ID_RULES: dict[str, Rule] = {"maker": maker.apply, "hs_code": hs_code.apply}
TEXT_CATEGORIES = {Category.law_change, Category.policy_news}


def disabled_rules() -> set[str]:
    """config/b1/match.json의 disabled_rules (예: ["maker"]). 파일이 없으면 모두 켬."""
    if not MATCH_JSON.exists():
        return set()
    return set(json.loads(MATCH_JSON.read_text(encoding="utf-8")).get("disabled_rules", []))


def judge(
    info: ExtractedInfo,
    customers: list[Customer],
    category: Category | None = None,
    text: str = "",
) -> list[CustomerMatch]:
    by_text = category in TEXT_CATEGORIES
    food = bool(info.food_type_std or info.food_type_raw)
    off = disabled_rules()
    id_rules = [f for name, f in ID_RULES.items() if name not in off]
    if food and info.origin_country:
        rules = id_rules + [
            origin_food_type.apply,
            product.apply,
            food_type_parent.apply,
            food_type_only.apply,
        ]
    elif food:
        # 원산지 칸이 없는 자료(예: 수입식품 회수·판매중지): 원산지를 따지지 않는 키워드
        # (전 국가·화면 입력 품목)는 3번·3-1번으로 보고, 나머지는 RULES.md 11-2의 5번
        # "식품유형만 일치 → 관련 후보(medium, 검토 필요)"로 본다.
        rules = id_rules + [origin_food_type.apply, product.apply, food_type_only.apply]
    else:
        rules = id_rules
    out: list[CustomerMatch] = []
    for c in customers:
        m = None
        for rule in rules:
            m = rule(info, c)
            if m:
                break
        if m is None and by_text:
            m = food_type_only.apply_text(info.item_id, text, c)
        if m is None:
            m = keyword.apply(info, c, text)  # 담당자 키워드 (항상 검토 필요)
        if m:
            out.append(m)
    return out


def by_ai_review(m: CustomerMatch) -> bool:
    """보고서 자동 생성 탭의 ai_review(KHS)가 정한 짝. 근거 끝에 " (AI 판단: …)"이 붙어 있다."""
    from app.core.auto_report.ai_review import AI_MARK

    return m.final_matched is None and AI_MARK in m.reason


def match_item(item_id: str, customers: list[Customer] | None = None) -> None:
    """규칙으로 다시 판단. 담당자 값(final_matched)과 ai_review가 정한 값은 남긴다.

    12-12 KHS 확인: 자동 탭 ai_review가 '검토 필요'를 대신 정한 값은 화면을 열 때(rejudge)·
    다시 분석할 때 지우지 않는다. 담당자가 직접 바꾼 값(final_*)이 가장 우선이다.
    """
    if load_error():
        return  # 고객사 목록을 못 읽으면 있던 판단을 지우지 않는다 (12-09)
    reviewed = [m for m in repo.list_matches_for_item(item_id) if by_ai_review(m)]
    repo.delete_ai_matches(item_id)
    for m in reviewed:
        repo.save_match(m)
    info = repo.get_extracted(item_id)
    if info is None:
        return
    sel = repo.get_selection(item_id)
    category = (sel.final_category or sel.ai_category) if sel else None
    raw = repo.get_raw(item_id)
    text = f"{raw.title}\n{raw.body}" if raw else ""
    kept = {m.customer_id for m in repo.list_matches_for_item(item_id)}
    for m in judge(info, customers or load_customers(), category, text):
        if m.customer_id not in kept:
            repo.save_match(m)


def clear_item(item_id: str) -> None:
    repo.delete_ai_matches(item_id)


def confirm_candidates(item_id: str) -> int:
    """담당자가 항목을 '관련'으로 정하면 그 항목의 △ 후보 고객사(AI 보통 신뢰도)도 확정한다 (12-09).

    메일(b2 section1)에는 확정된 고객사(final_matched=True 또는 AI 높음)만 들어간다. 항목만 관련으로
    바꾸고 △ 고객사를 그대로 두면 고객사별 요약에 '검토 필요'가 남고, 메일에서는 말없이 빠진다.
    담당자가 이미 정한 고객사(final_matched)는 건드리지 않는다 (AGENTS.md 0-5).
    확정한 수를 돌려준다.
    """
    n = 0
    for m in repo.list_matches_for_item(item_id):
        if m.final_matched is None and m.ai_matched and m.confidence != Confidence.high:
            m.final_matched = True
            repo.save_match(m)
            n += 1
    return n
