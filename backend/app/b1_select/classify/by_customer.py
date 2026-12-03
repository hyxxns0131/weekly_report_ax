"""B1-08 부적합·통관단계 검사지시의 AI 선별을 고객사 판단으로 정한다 (12-03 사용자 결정).

수집 규칙(keyword_rules)은 "수입식품 보고 대상인가"만 본다. 정보마루 부적합은 모두 대상이라
그대로 두면 전부 "관련"이 되어 메일 탭에 필요 없는 건이 넘어간다. 그래서 대상으로 본 부적합·
검사지시는 고객사 판단 결과로 AI 라벨을 다시 정한다.
- 확정 고객사(담당자 추가, 또는 손대지 않은 신뢰도 높음)가 있으면 → 관련
- 신뢰도 중간 후보(상위 분류·식품유형만·원산지 다름·담당자 키워드)만 있으면 → 검토 필요
- 고객사가 없으면 → 무관
수집 규칙이 이미 검토 필요·무관으로 본 항목, 법령·정책 소식은 바꾸지 않는다.
담당자가 고친 final_label은 건드리지 않는다 (AGENTS.md 0-5). 메일 탭은 최종 라벨이 관련인
항목만 받는다 (b1_select/result.py).
"""

from app.core.schema import Category, Confidence, CustomerMatch, Label
from app.core.storage import repo

TARGET = {Category.unfit, Category.inspection_order}
MARK = " · 고객사 판단: "  # ai_reason 뒤에 붙인다. 다시 정할 때 이 앞부분이 수집 규칙 사유


def _matched(m: CustomerMatch) -> bool:
    return m.final_matched if m.final_matched is not None else m.ai_matched


def _sure(m: CustomerMatch) -> bool:
    if m.final_matched is not None:
        return m.final_matched
    return m.ai_matched and m.confidence == Confidence.high


def label_from(matches: list[CustomerMatch]) -> tuple[Label, str]:
    sure = [m for m in matches if _sure(m)]
    maybe = [m for m in matches if _matched(m) and not _sure(m)]
    if sure:
        return Label.relevant, f"관련 고객사 {len(sure)}곳"
    if maybe:
        return Label.review_needed, f"검토 필요 후보 {len(maybe)}곳"
    return Label.irrelevant, "관련 고객사 없음"


def relabel(item_id: str) -> Label | None:
    """고객사 판단 뒤에 부른다. 바뀐 AI 라벨(대상이 아니면 None)."""
    sel = repo.get_selection(item_id)
    if sel is None or sel.ai_category not in TARGET:
        return None
    base = sel.ai_reason.split(MARK)[0]
    if MARK not in sel.ai_reason and sel.ai_label != Label.relevant:
        return None  # 수집 규칙이 검토 필요·무관으로 본 항목은 그대로
    label, why = label_from(repo.list_matches_for_item(item_id))
    sel.ai_label = label
    sel.ai_reason = f"{base}{MARK}{why}"
    repo.save_selection(sel, prompt_version="keyword_rules+customer")
    return label
