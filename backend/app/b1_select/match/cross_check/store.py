"""교차검증 결과 반영과 기록.

고객사 짝 (12-12 사용자 결정)
- 두 AI 관련 → △ 후보 (ai_matched=True, 신뢰도 보통). 확정은 담당자가 한다.
  규칙 판단이 없던 짝이면 새로 만든다. MatchRule에 'ai' 값이 없어 food_type_only로 두고
  근거 앞에 "AI 교차검증:"을 붙인다 (KHW에 MatchRule.ai 추가 요청).
- 두 AI 무관 → 규칙 △ 짝이면 무관으로 내린다 (ai_matched=False). 규칙 판단이 없던 짝은 그대로.
- 의견 갈림 → △ 후보로 두고 근거에 두 AI 답을 같이 적는다 (누락이 더 위험, 원칙 4).
- 확인 못 함 → 바꾸지 않는다.
담당자가 정한 짝(final_matched)·카드(final_label)는 건드리지 않는다 (AGENTS.md 0-5).

카드 라벨
- 부적합·검사지시: 짝 결과로 by_customer.relabel이 다시 정한다.
- 법령·정책 소식·공지: 두 AI 모두 보고 대상 아님 → 무관. 규칙이 무관으로 본 글을 AI가 대상이라고
  하거나 의견이 갈리면 → 검토 필요.

원래 답(두 회사, 재질문 여부, 모델, 걸린 시간)은 data/b1_cross_check.json에
{회차: {정보 id: 기록}}으로 남긴다 (커밋 안 함, DB 표를 만들지 않음).
"""

import json
from pathlib import Path
from typing import Any

from app.b1_select.match.cross_check.compare import CustomerVerdict, TargetVerdict
from app.b1_select.match.cross_check.targets import sure
from app.core.config import get_settings
from app.core.schema import Category, Confidence, CustomerMatch, Label, MatchRule
from app.core.storage import repo

MARK = " · AI 교차검증: "
PREFIX = "AI 교차검증: "
PROMPT_VERSION = "match_assist.v1"
TARGET_CATS = {Category.unfit, Category.inspection_order}
WORD = {True: "관련", False: "무관", None: "?"}


def log_path() -> Path:
    return get_settings().data_dir / "b1_cross_check.json"


def load_log() -> dict[str, Any]:
    p = log_path()
    if not p.exists():
        return {}
    try:
        data: dict[str, Any] = json.loads(p.read_text(encoding="utf-8"))
        return data
    except ValueError:
        return {}


def save_log(run_id: int, item_id: str, record: dict[str, Any]) -> None:
    data = load_log()
    data.setdefault(str(run_id), {})[item_id] = record
    p = log_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _base(reason: str) -> str:
    """지난 교차검증 꼬리를 뗀 규칙 근거."""
    if reason.startswith(PREFIX):
        return ""
    return reason.split(MARK)[0]


def _with(base: str, tail: str) -> str:
    return f"{base}{MARK}{tail}" if base else f"{PREFIX}{tail}"


def _short(s: str, n: int = 60) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _split_text(v: CustomerVerdict) -> str:
    return (
        f"의견 갈림 (OpenAI: {WORD[v.openai_related]} · {_short(v.openai_reason, 40)}"
        f" / Claude: {WORD[v.claude_related]} · {_short(v.claude_reason, 40)})"
    )


def apply_customers(item_id: str, verdicts: list[CustomerVerdict]) -> dict[str, int]:
    """짝 결과를 customer_match에 반영. 바뀐 수를 돌려준다."""
    count = {"added": 0, "lowered": 0, "split": 0}
    rows = {m.customer_id: m for m in repo.list_matches_for_item(item_id)}
    for v in verdicts:
        m = rows.get(v.customer_id)
        if m is not None and sure(m):
            continue  # 담당자가 정했거나 규칙이 신뢰도 높음으로 붙인 짝
        if v.verdict == "failed":
            continue
        if v.verdict == "agree_unrelated":
            if m is None or not m.ai_matched:
                continue
            m.ai_matched = False
            m.reason = _with(_base(m.reason), f"두 AI 무관 · {_short(v.openai_reason)}")
            repo.save_match(m)
            count["lowered"] += 1
            continue
        tail = (
            f"두 AI 관련 · {_short(v.openai_reason)}"
            if v.verdict == "agree_related"
            else _split_text(v)
        )
        if m is None:
            m = CustomerMatch(
                item_id=item_id,
                customer_id=v.customer_id,
                ai_matched=True,
                rule=MatchRule.food_type_only,
                confidence=Confidence.medium,
                reason="",
            )
            count["added"] += 1
        m.ai_matched = True
        m.confidence = Confidence.medium
        m.reason = _with(_base(m.reason), tail)
        repo.save_match(m)
        if v.verdict == "split":
            count["split"] += 1
    return count


def apply_label(item_id: str, category: Category | None, tv: TargetVerdict) -> Label | None:
    """카드 라벨 다시 정하기. 바뀐 AI 라벨(그대로면 None)."""
    if category in TARGET_CATS:
        from app.b1_select.classify.by_customer import relabel

        return relabel(item_id)
    sel = repo.get_selection(item_id)
    if sel is None or sel.final_label is not None or tv.verdict == "failed":
        return None
    base = sel.ai_reason.split(MARK)[0]
    new: Label | None = None
    if tv.verdict == "agree_not_target":
        new, tail = Label.irrelevant, f"두 AI 보고 대상 아님 · {_short(tv.openai_reason)}"
    elif sel.ai_label == Label.irrelevant and tv.verdict == "agree_target":
        new, tail = Label.review_needed, f"두 AI 보고 대상 · {_short(tv.openai_reason)}"
    elif sel.ai_label == Label.irrelevant and tv.verdict == "split":
        new, tail = Label.review_needed, "보고 대상인지 AI 의견 갈림"
    if new is None:
        return None
    sel.ai_label = new
    sel.ai_reason = f"{base}{MARK}{tail}"
    repo.save_selection(sel, prompt_version=PROMPT_VERSION)
    return new
