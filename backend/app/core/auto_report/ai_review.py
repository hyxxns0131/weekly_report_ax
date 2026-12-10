"""보고서 자동 생성: '검토 필요'를 사람 대신 AI가 정한다 (KHS, 12-10 사용자 요청).

기존 탭은 담당자가 '검토 필요'를 관련/무관으로 정해야 메일 탭으로 넘어간다(b1 결과 409).
자동 생성 탭은 사람 확인 없이 끝까지 가야 하므로, 남은 '검토 필요'를 AI(core/llm.py)가 정한다.

- 담당자가 이미 정한 값(final_label, final_matched)은 건드리지 않는다. AI 판단은 ai_* 칸에만 쓴다
  (AGENTS.md 0-5). 화면에는 그대로 "AI 결과 · 담당자 확인 전"으로 보인다.
- △ 고객사 후보(신뢰도 중간, 담당자 미확정)가 있는 항목: 후보마다 관련/무관을 AI가 정한다.
  관련 → ai_matched=True·신뢰도 high, 무관 → ai_matched=False. 그다음 b1 규칙(relabel)으로
  항목 라벨을 다시 정한다 (확정 고객사가 있으면 관련, 없으면 무관).
- 고객사 후보 없이 수집 규칙이 '검토 필요'로 둔 항목: 관련/무관을 AI가 정한다.
- 보내는 것: 공개 원문(제목·본문 앞부분·추출 칸)과 고객사 가명 ID·키워드(원산지-식품유형)만.
  고객사 이름은 보내지 않고, 원문에 이름이 있으면 masking으로 가린다 (AGENTS.md 7장 4·5).
- 애매하면 관련으로 (주간 보고서는 누락이 더 위험, AGENTS.md 원칙 4).
- AI가 꺼져 있거나 실패한 항목은 그대로 '검토 필요'로 남는다 → 자동 생성은 그 단계에서 멈춘다.
"""

import json
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.core import llm, masking
from app.core.config import REPO_ROOT
from app.core.schema import Confidence, Label
from app.core.storage import repo

PROMPT_VERSION = "auto_review.v1"
PROMPT = REPO_ROOT / "backend" / "prompts" / "core" / f"{PROMPT_VERSION}.md"
BODY_CHARS = 1200
AI_MARK = " (AI 판단: "


class _AiCustomer(BaseModel):
    customer_id: str
    related: bool
    reason: str = ""


class _AiOut(BaseModel):
    label: Literal["relevant", "irrelevant"]
    reason: str = ""
    customers: list[_AiCustomer] = Field(default_factory=list)


class ReviewResult(BaseModel):
    decided: int = 0  # AI가 정한 항목 수
    relevant: int = 0
    irrelevant: int = 0
    failed: int = 0  # AI가 못 정해 '검토 필요'로 남은 항목
    message: str = ""


def _label(item_id: str) -> Label | None:
    sel = repo.get_selection(item_id)
    if sel is None:
        return None
    return sel.final_label or sel.ai_label


def _profiles(ids: list[str]) -> list[dict[str, Any]]:
    """고객사 가명 ID + 키워드만 (이름·제조사 이름은 보내지 않는다)."""
    from app.b1_select.match.customers import load_customers

    out = []
    for c in load_customers():
        if c.customer_id not in ids:
            continue
        out.append(
            {
                "customer_id": c.customer_id,
                "keywords": [
                    f"{k.origin_country or '전 국가'}-{k.food_type}" for k in c.keywords[:40]
                ],
                "food_types": c.food_types[:20],
                "origins": c.origins[:20],
            }
        )
    return out


def _user(item_id: str, pending_ids: list[str], names: masking.NameMap) -> str:
    raw = repo.get_raw(item_id)
    ext = repo.get_extracted(item_id)
    sel = repo.get_selection(item_id)
    data: dict[str, Any] = {
        "item": {
            "title": raw.title if raw else "",
            "body": (raw.body if raw else "")[:BODY_CHARS],
            "category": str(sel.final_category or sel.ai_category) if sel else None,
            "product": (ext.product_name_ko or ext.product_name_en) if ext else None,
            "food_type": (ext.food_type_std or ext.food_type_raw) if ext else None,
            "origin_country": ext.origin_country if ext else None,
            "violation": ext.violation if ext else None,
        },
        "candidate_customers": _profiles(pending_ids),
    }
    return masking.mask(json.dumps(data, ensure_ascii=False), names)


def _ask(user: str) -> _AiOut:
    system = PROMPT.read_text(encoding="utf-8")
    for _ in range(2):  # 형식이 틀리면 1번만 다시 (AGENTS.md 7장 2)
        try:
            return _AiOut.model_validate(llm.call_json(system, user, PROMPT_VERSION))
        except ValidationError:
            continue
    raise llm.AiError("AI 결과 형식 오류")


def _apply(item_id: str, out: _AiOut, pending_ids: list[str]) -> Label | None:
    from app.b1_select.classify.by_customer import relabel

    if pending_ids:
        said = {c.customer_id: c for c in out.customers}
        for m in repo.list_matches_for_item(item_id):
            if m.customer_id not in pending_ids or m.final_matched is not None:
                continue
            got = said.get(m.customer_id)
            related = got.related if got else True  # 답이 없으면 관련으로 (누락 방지)
            why = (got.reason if got else "") or ("관련" if related else "무관")
            m.ai_matched = related
            m.confidence = Confidence.high
            m.reason = f"{m.reason.split(AI_MARK)[0]}{AI_MARK}{why})"
            repo.save_match(m)
        new = relabel(item_id)
        if new is not None and new != Label.review_needed:
            return new
    sel = repo.get_selection(item_id)
    if sel is None or sel.final_label is not None:
        return None
    sel.ai_label = Label(out.label)
    sel.ai_reason = f"{sel.ai_reason.split(AI_MARK)[0]}{AI_MARK}{out.reason or out.label})"
    repo.save_selection(sel, prompt_version=PROMPT_VERSION)
    return sel.ai_label


def review(run_id: int) -> ReviewResult:
    """이 회차에서 담당자가 정하지 않은 '검토 필요'(△ 후보 포함)를 AI가 정한다."""
    from app.b1_select.classify.by_customer import pending
    from app.b1_select.match.customers import known, names

    res = ReviewResult()
    todo: list[tuple[str, list[str]]] = []
    for raw in repo.list_raw(run_id):
        sel = repo.get_selection(raw.id)
        if sel is None or sel.final_label is not None:
            continue
        label = sel.ai_label
        maybe = [m.customer_id for m in pending(known(repo.list_matches_for_item(raw.id)))]
        if label == Label.review_needed or (label == Label.relevant and maybe):
            todo.append((raw.id, maybe))
    if not todo:
        res.message = "AI가 정할 '검토 필요'가 없어요"
        return res
    name_map = names()
    for item_id, maybe in todo:
        try:
            out = _ask(_user(item_id, maybe, name_map))
        except llm.AiError as e:
            res.failed += 1
            res.message = f"AI를 쓰지 못한 항목이 있어요: {e}"
            continue
        got = _apply(item_id, out, maybe)
        if got is None or got == Label.review_needed:
            res.failed += 1
            continue
        res.decided += 1
        res.relevant += got == Label.relevant
        res.irrelevant += got == Label.irrelevant
    if not res.message:
        res.message = f"AI가 {res.decided}건 정함 (관련 {res.relevant} · 무관 {res.irrelevant})"
    return res
