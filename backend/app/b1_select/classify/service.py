"""B1-08 관련/무관/검토 필요 분류.

순서: LLM 분류(준비되면) → 없으면 순서형 규칙 Q1~Q4(keyword_rules)
→ 게시일 없는 자동 수집 자료는 '관련'을 '검토 필요'로(no_date, 12-07).
재실행 때 final_*는 덮어쓰지 않는다.
자동 탭 ai_review(KHS)가 '검토 필요'를 대신 정한 라벨(근거에 " (AI 판단: …)")은, 규칙이 여전히
'검토 필요'로 볼 때 남긴다 (12-12 KHS 확인). 규칙이 관련·무관으로 분명히 정하면 규칙을 따른다.
"""

from app.b1_select.classify import keyword_rules, llm_classifier, no_date
from app.core.schema import Label, Selection
from app.core.storage import repo


def _by_ai_review(reason: str) -> bool:
    from app.core.auto_report.ai_review import AI_MARK

    return AI_MARK in reason


def classify_item(item_id: str, title: str, body: str, source: str | None = None) -> Selection:
    """source를 안 주면 저장된 원문에서 찾는다(Q1 목록 출처 판단에 필요)."""
    raw = repo.get_raw(item_id)
    if source is None:
        source = raw.source.value if raw else None
    sel = llm_classifier.classify(item_id, title, body)
    if sel is None:
        label, category, reason, quote = keyword_rules.classify(title, body, source)
        sel = Selection(
            item_id=item_id,
            ai_label=label,
            ai_category=category,
            ai_reason=reason,
            evidence_quote=quote,
        )
    if raw is not None and no_date.applies(sel.ai_label, source, raw.posted_at):
        sel.ai_label = Label.review_needed
        sel.ai_reason = f"{sel.ai_reason} · {no_date.REASON}" if sel.ai_reason else no_date.REASON
    old = repo.get_selection(item_id)
    if old and sel.ai_label == Label.review_needed and _by_ai_review(old.ai_reason):
        sel.ai_label, sel.ai_reason = old.ai_label, old.ai_reason
    if old:
        sel.final_label = old.final_label
        sel.final_category = old.final_category
        sel.reviewed_by = old.reviewed_by
        sel.reviewed_at = old.reviewed_at
    repo.save_selection(sel, prompt_version="keyword_rules")
    return sel


def run_classify(run_id: int) -> None:
    for raw in repo.list_raw(run_id):
        classify_item(raw.id, raw.title, raw.body, raw.source.value)
