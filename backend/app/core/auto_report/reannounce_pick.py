"""법령 재안내 자동 고르기 (보고서 자동 생성, 12-10 사용자 요청).

- 이번 주 메일로 가는 새 개정이 없는 주에만 쓴다(service.py가 판단).
- 후보: 이 주 법령 목록 중 보고 기간 밖인 개정(= 이미 안내했거나 곧 시행)에서,
  공포·시행이 최근 LOOKBACK_DAYS일 안이거나 시행이 앞으로인 것. 최근 RECENT_WEEKS주에
  재안내를 허용한 법령은 뺀다.
- AI(core/llm.py)는 후보 중 "다시 알릴 만큼 중요한 것"을 MAX_PICKS건까지 **고르기만** 한다.
  보내는 것은 공개 법령 정보(법령명·구분·날짜·요지)뿐이고 고객사 정보는 넣지 않는다.
  글 내용은 기존 재안내 글(b1 law/reannounce + b2 section2_law)이 저장된 원문 값으로 만든다.
- AI가 꺼져 있거나 실패하면 규칙: 곧 시행(가까운 순) → 최근 시행(가까운 순)에서 1건.
"""

import json
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.b1_select.law import notices, reannounce, watch
from app.b1_select.result import in_period
from app.core import llm
from app.core.config import REPO_ROOT, get_settings
from app.core.schema import LawChange
from app.core.storage import local_db, repo

PROMPT_VERSION = "auto_reannounce.v1"
PROMPT = REPO_ROOT / "backend" / "prompts" / "core" / f"{PROMPT_VERSION}.md"
LOOKBACK_DAYS = 21  # 전주·전전주·3주 전
RECENT_WEEKS = 4
MAX_PICKS = 2
SUMMARY_CHARS = 400


class Pick(BaseModel):
    law_ids: list[str]
    laws: list[LawChange] = Field(default_factory=list)  # 고른 법령 (이 회차 목록에 없으면 저장용)
    notes: list[str] = Field(default_factory=list)  # 다시 찾기 중 실패한 출처
    by_ai: bool
    reason: str  # 화면에 보이는 고른 이유 (AI가 쓴 이유 또는 규칙 설명)


class _AiPick(BaseModel):
    law_id: str
    reason: str = ""


class _AiOut(BaseModel):
    picks: list[_AiPick] = Field(default_factory=list)


def _recent_allowed(run_id: int) -> set[str]:
    """이 주 앞 RECENT_WEEKS주에 재안내를 허용한 법령 id."""
    run = local_db.get_run(run_id)
    if run is None:
        return set()
    end = date.fromisoformat(run.period_end[:10])
    before = sorted(
        (r for r in local_db.list_runs() if date.fromisoformat(r.period_end[:10]) < end),
        key=lambda r: r.period_end,
        reverse=True,
    )[:RECENT_WEEKS]
    out: set[str] = set()
    for r in before:
        out |= set(reannounce.allowed_ids(r.id))
    return out


def _fresh(lo: date, hi: date, notes: list[str]) -> list[LawChange]:
    """지난 몇 주 법령을 b1 법령 출처(법제처 → 드라이브 → Supabase)에서 다시 찾는다.

    b1 수집은 이번 주(공포일 기준)만 고르므로 지난 주 개정은 이번 회차 목록에 없다.
    같은 출처 함수를 날짜만 앞당겨 부른다. demo 모드(키 없음)면 demo 자료만.
    """
    from app.b1_select.law import service as law_service  # 순서상 늦게 (b1이 core를 불러온다)

    errors: list[str] = []
    s = get_settings()
    cfg = law_service.law_source()
    try:
        if cfg.get("mode") == "demo" or not (s.law_api_oc or s.drive_law_folder_id):
            found = law_service._from_demo(cfg, errors)  # noqa: SLF001
        else:
            found = law_service._from_law_api(lo, hi, errors)  # noqa: SLF001
            found += law_service._from_drive(errors, [])  # noqa: SLF001
            found += law_service._from_supabase(errors)  # noqa: SLF001
    except Exception as e:  # noqa: BLE001 - 다시 찾기가 실패해도 기록·지난 회차로 고른다
        errors.append(str(e))
        found = []
    found += list(watch._load().values())  # noqa: SLF001 - 한 번 본 법령 기록
    notes += errors
    return found


def candidates(run_id: int, today: date, notes: list[str] | None = None) -> list[LawChange]:
    """재안내 후보: 보고 기간 밖이고, 공포·시행이 지난 LOOKBACK_DAYS일 안이거나 곧 시행인 개정.

    출처: 이 회차 법령 목록 + 지난 회차 법령 목록 + b1 법령 출처를 지난 몇 주로 다시 찾은 것.
    날짜가 하나도 없는 법령은 뺀다(기간 안으로 여겨져 메일 탭을 잠글 수 있어서).
    """
    notes = notes if notes is not None else []
    run = local_db.get_run(run_id)
    if run is None:
        return []
    start = date.fromisoformat(run.period_start[:10])
    end = date.fromisoformat(run.period_end[:10])
    since = start - timedelta(days=LOOKBACK_DAYS)
    pool: dict[str, LawChange] = {}
    for law in _fresh(since, start - timedelta(days=1), notes):
        pool.setdefault(law.id, law)
    for r in local_db.list_runs():
        if r.id == run_id or date.fromisoformat(r.period_end[:10]) >= since:
            for law in repo.list_law(r.id):
                pool[law.id] = law  # 회차에 저장된 값(담당자 요지 포함)이 우선
    skip = _recent_allowed(run_id)
    out: list[LawChange] = []
    for law in pool.values():
        if law.id in skip or notices.is_notice(law):
            continue
        days = [d for d in (law.promulgated_at, law.effective_at) if d is not None]
        if not days or in_period(law, start, end):
            continue
        upcoming = law.effective_at is not None and law.effective_at >= today
        if upcoming or any(since <= d <= end for d in days):
            out.append(law)
    return out


def rule_pick(laws: list[LawChange], today: date) -> list[str]:
    """곧 시행(가까운 순) → 최근 시행(가까운 순)에서 1건."""
    soon = sorted(
        (x for x in laws if x.effective_at and x.effective_at >= today),
        key=lambda x: x.effective_at or today,
    )
    past = sorted(
        (x for x in laws if x.effective_at and x.effective_at < today),
        key=lambda x: x.effective_at or today,
        reverse=True,
    )
    rest = [x for x in laws if x.effective_at is None]
    ordered = [*soon, *past, *rest]
    return [ordered[0].id] if ordered else []


def _brief(law: LawChange) -> dict[str, Any]:
    summary = (law.final_summary or law.ai_summary or "").strip()
    return {
        "law_id": law.id,
        "law_name": law.law_name,
        "change_type": law.change_type,
        "promulgated_at": law.promulgated_at.isoformat() if law.promulgated_at else None,
        "effective_at": law.effective_at.isoformat() if law.effective_at else None,
        "summary": summary[:SUMMARY_CHARS] or None,
        "related_food_types": law.related_food_types,
    }


def ai_pick(laws: list[LawChange], today: date) -> list[_AiPick]:
    """AI 고르기. 실패하면 llm.AiError. 형식이 틀리면 1번만 다시 부른다 (AGENTS.md 7장 2)."""
    system = PROMPT.read_text(encoding="utf-8")
    user = json.dumps(
        {
            "today": today.isoformat(),
            "max_picks": MAX_PICKS,
            "candidates": [_brief(x) for x in laws],
        },
        ensure_ascii=False,
    )
    known = {x.id for x in laws}
    for _ in range(2):
        try:
            out = _AiOut.model_validate(llm.call_json(system, user, PROMPT_VERSION))
        except ValidationError:
            continue
        picks: list[_AiPick] = []
        for p in out.picks:
            if p.law_id in known and p.law_id not in {q.law_id for q in picks}:
                picks.append(p)
        return picks[:MAX_PICKS]
    raise llm.AiError("AI 결과 형식 오류")


def pick(run_id: int, today: date) -> Pick:
    notes: list[str] = []
    laws = candidates(run_id, today, notes)
    by_id = {x.id: x for x in laws}
    if not laws:
        return Pick(
            law_ids=[],
            by_ai=False,
            reason="지난 3주 안에 다시 안내할 법령 개정이 없어요",
            notes=notes,
        )
    try:
        picks = ai_pick(laws, today)
    except llm.AiError as e:
        ids = rule_pick(laws, today)
        reason = f"AI를 쓰지 못해({e}) 시행일이 가까운 개정을 골랐어요"
        return Pick(
            law_ids=ids, laws=[by_id[i] for i in ids], by_ai=False, reason=reason, notes=notes
        )
    if not picks:
        ids = rule_pick(laws, today)
        reason = "AI가 고른 개정이 없어 시행일이 가까운 개정을 골랐어요"
        return Pick(
            law_ids=ids, laws=[by_id[i] for i in ids], by_ai=False, reason=reason, notes=notes
        )
    ids = [p.law_id for p in picks]
    reason = " / ".join(p.reason.strip() for p in picks if p.reason.strip()) or "AI가 골랐어요"
    return Pick(law_ids=ids, laws=[by_id[i] for i in ids], by_ai=True, reason=reason, notes=notes)
