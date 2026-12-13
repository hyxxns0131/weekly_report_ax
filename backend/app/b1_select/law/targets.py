"""B1-13 법령 대상 제품·조건 (12-08 기업 피드백, 12-09 사용자 결정).

- AI 초안: law/ai_summary.py가 요약과 함께 만든다(프롬프트 law_summary.v2).
  근거 문장이 원문에 없으면 '확인 필요'(unclear)로 내린다.
- 담당자 수정본: data/b1_law_targets.json에 {법령 id: {products, conditions, by, at}}로 둔다
  (공개 법령 정보라 고객사명 없음, 커밋 안 함). 법령 id 기준이라 다음 주차 재안내에도 그대로 쓴다.
- 판정: 관련 고객사가 있는데 대상 제품이 '확인 필요'면 법령을 검토 필요로 둔다(law/customers.state).
  관련 고객사가 없으면 대상 제품과 상관없이 "관련 고객사 없음".
  항목 '검토 필요' 칸으로는 옮기지 않는다(법령 카드에만 표시).
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.b1_select.law import ai_summary
from app.core.config import get_settings

ALL_FOODS = "식품 전반"


class TargetEdit(BaseModel):
    products: str = ""
    conditions: str = ""
    by: str | None = None
    at: datetime | None = None


class LawTarget(BaseModel):
    """화면·b2가 쓰는 값. 담당자 수정본이 있으면 그것, 없으면 AI 초안."""

    law_id: str
    products: str = ""
    conditions: str = ""
    scope: ai_summary.Scope = "unclear"
    evidence: str = ""  # AI가 근거로 든 원문 문장
    source: Literal["staff", "ai", "none"] = "none"  # none = 아직 요약 전
    unclear: bool = False  # 대상 제품 확인 필요 (관련 고객사가 있으면 법령이 검토 필요)
    ai_products: str = ""
    ai_conditions: str = ""
    edited_by: str | None = None
    edited_at: datetime | None = None


def _file() -> Path:
    return get_settings().data_dir / "b1_law_targets.json"


def _load() -> dict[str, TargetEdit]:
    try:
        raw = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {k: TargetEdit.model_validate(v) for k, v in raw.items() if isinstance(v, dict)}


def save(law_id: str, products: str, conditions: str, by: str | None) -> TargetEdit | None:
    """담당자 수정본 저장. 둘 다 비우면 지워서 AI 초안으로 돌아간다."""
    data = _load()
    products, conditions = products.strip(), conditions.strip()
    if not products and not conditions:
        data.pop(law_id, None)
        edit = None
    else:
        edit = TargetEdit(products=products, conditions=conditions, by=by, at=datetime.now())
        data[law_id] = edit
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    body = {k: v.model_dump(mode="json") for k, v in data.items()}
    f.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
    return edit


def merge(law_id: str, ai: ai_summary.Summary | None, edit: TargetEdit | None) -> LawTarget:
    out = LawTarget(law_id=law_id)
    if ai is not None:
        out.scope = ai.target_scope
        out.evidence = ai.target_evidence
        out.ai_products = ai.target_products
        out.ai_conditions = ai.conditions
        out.products, out.conditions = ai.target_products, ai.conditions
        out.source = "ai"
    if edit is not None:
        out.products = edit.products or out.products
        out.conditions = edit.conditions or out.conditions
        out.edited_by, out.edited_at = edit.by, edit.at
        if edit.products:
            out.source = "staff"
    # 요약 전(none)은 막지 않는다.
    # AI 초안이 '확인 필요'이고 담당자가 대상 제품을 안 적었으면 확인 필요
    out.unclear = out.source == "ai" and (out.scope == "unclear" or not out.products.strip())
    return out


def get(law_id: str) -> LawTarget:
    return merge(law_id, ai_summary.get(law_id), _load().get(law_id))


def for_laws(law_ids: list[str]) -> dict[str, LawTarget]:
    summaries = ai_summary._load()
    edits = _load()
    return {i: merge(i, summaries.get(i), edits.get(i)) for i in law_ids}
