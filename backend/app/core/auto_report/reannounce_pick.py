"""법령 재안내 자동 만들기 (보고서 자동 생성, 12-10 사용자 요청 · 12-11 SAMC 기준·화주별 AI).

후보 (12-11, 메일 탭과 같은 규칙)
- b1 `law/announced.candidates(run_id)`: 예전에 고객사에게 **안내한 적 있는** 법령 중
  시행일이 그 주 마감일 기준 6개월 전 ~ 6개월 뒤. **시행일이 없는 법령은 뺀다.**
- 담당자가 고르지 않는다 (12/11 HS). 후보 전부(곧 시행 + 이미 시행)를 AI에 넘긴다.

받는 고객사 (b1이 먼저, AI가 그 안에서)
1. b1 `law/customers.reannounce_to`: 예전에 받은 고객사 → 기록이 없으면 지금 관련 고객사.
   둘 다 없으면 전체 고객사를 후보로 AI가 고른다 (12/11 HS).
   AI가 없으면 그 법령은 담당자용 요약에만.
2. 그 안에서 AI가 **고객사마다** 고객사 키워드를 읽고 법령별 중요도를 따져 그 고객사 메일에
   넣을 법령을 고른다 (12-11 HS: "모두 같은 법령이 들어가는 게 아니라 화주별로").
   - 보내는 것: 고객사 가명 ID·키워드 + 공개 법령 정보. 고객사 이름은 masking으로 가린다.
   - AI가 꺼졌거나 실패하면 b1이 정한 고객사에 모두 넣는다(누락 방지, 원칙 4).
     전체 고객사를 후보로 둔 법령은 이때 고객사 메일에 넣지 않는다(모든 고객사에 가지 않게).
   - 담당자가 b1 법령 카드에서 직접 넣은 고객사는 AI가 빼지 않는다.
3. 재안내 글(= 담당자용 요약)에는 한 고객사라도 받는 법령을 모두 넣는다 (12/11 HS:
   "담당자용은 모든 화주에게 준 재안내 법령이 다 들어가야"). b1이 받는 고객사를 정하지 못한
   법령은 AI가 아무 고객사에도 넣지 않아도 담당자용 요약에는 넣는다.
   AI가 모든 고객사에서 뺀 법령만 빠진다.
   이번 주 새 개정이 없으면 재안내는 꼭 한다 (12/11 HS): 그래서 넣을 법령이 하나도 안 남으면
   후보 전부를 담당자용 요약에 넣는다.
4. 결과는 보고서 저장 칸 `auto_reannounce_keep` {법령명(공백 없앰): [고객사 id]}에 두고,
   b2 보고서 조립이 고객사 메일을 거를 때 `narrow()`로 b1 목록을 그 안으로 줄인다.
   재안내 글이 이 탭이 만든 그대로일 때만 쓴다(담당자가 메일 탭에서 글을 고치면 b1 값 그대로).
"""

import json
from datetime import date
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.core import llm, masking
from app.core.config import REPO_ROOT

PROMPT_VERSION = "auto_reannounce_customer.v1"
PROMPT = REPO_ROOT / "backend" / "prompts" / "core" / f"{PROMPT_VERSION}.md"
SUMMARY_CHARS = 400
SOON = "곧 시행"  # b1 announced.SOON과 같은 값 (b1을 늦게 불러오려고 따로 둔다)
UNDATED = "시행일 확인 필요"
KEEP = "auto_reannounce_keep"  # 보고서 저장 칸: {법령명 키: [고객사 id]}
TEXT = "auto_reannounce_text"  # 보고서 저장 칸: 이 탭이 만든 재안내 글 (담당자가 고쳤는지 비교)


def law_key(name: str | None) -> str:
    return "".join((name or "").split())


class CustomerPick(BaseModel):
    customer_id: str
    law_ids: list[str]  # 이 고객사 메일에 넣는 재안내 법령
    dropped: list[str] = Field(default_factory=list)  # b1은 받는다고 했지만 AI가 뺀 법령
    reason: str = ""
    by_ai: bool


class Assign(BaseModel):
    rows: list[dict[str, Any]]  # 재안내 글(담당자용 요약)에 넣는 법령 (b1 후보 모양)
    keep: dict[str, list[str]]  # {법령명 키: [고객사 id]}
    customers: list[CustomerPick]
    by_ai: bool
    reason: str


class _AiPick(BaseModel):
    law_id: str
    importance: str = ""
    reason: str = ""


class _AiOut(BaseModel):
    picks: list[_AiPick] = Field(default_factory=list)


def candidates(run_id: int) -> list[dict[str, Any]]:
    """b1 재안내 후보 중 시행일이 있는 것. 한 줄 = item 칸 + when·last_announced·how."""
    from app.b1_select.law import announced  # 순서상 늦게 (b1이 core를 불러온다)

    try:
        rows = announced.candidates(run_id)
    except KeyError:
        return []
    return [
        {
            **c.item.model_dump(mode="json"),
            "when": c.when,
            "last_announced": c.last_announced,
            "how": c.how,
        }
        for c in rows
        if c.when != UNDATED and c.item.effective_at is not None
    ]


def pool(run_id: int) -> list[dict[str, Any]]:
    """이번 주 재안내 후보 전부 (곧 시행 + 이미 시행). 어느 고객사에 넣을지는 assign()이 정한다."""
    return candidates(run_id)


def _brief(row: dict[str, Any]) -> dict[str, Any]:
    summary = str(row.get("summary") or row.get("ai_summary") or "").strip()
    return {
        "law_id": row.get("law_id"),
        "law_name": row.get("law_name"),
        "change_type": row.get("change_type"),
        "effective_at": row.get("effective_at"),
        "when": row.get("when"),
        "target_products": row.get("target_products"),
        "summary": summary[:SUMMARY_CHARS] or None,
    }


def ai_pick(
    profile: dict[str, Any], rows: list[dict[str, Any]], today: str, names: masking.NameMap
) -> list[_AiPick]:
    """한 고객사에 넣을 법령을 AI가 고른다. 실패하면 llm.AiError. 형식 오류는 1번만 다시."""
    system = PROMPT.read_text(encoding="utf-8")
    data = {"today": today, "customer": profile, "laws": [_brief(x) for x in rows]}
    user = masking.mask(json.dumps(data, ensure_ascii=False), names)
    known = {str(x.get("law_id")) for x in rows}
    for _ in range(2):
        try:
            out = _AiOut.model_validate(llm.call_json(system, user, PROMPT_VERSION))
        except ValidationError:
            continue
        picks: list[_AiPick] = []
        for p in out.picks:
            if p.law_id in known and p.law_id not in {q.law_id for q in picks}:
                picks.append(p)
        return picks
    raise llm.AiError("AI 결과 형식 오류")


def _laws(run_id: int) -> dict[str, Any]:
    """후보 id → b1 LawChange (받는 고객사 판단에 원문 칸이 필요하다)."""
    from app.b1_select.law import announced
    from app.core.storage import local_db

    run = local_db.get_run(run_id)
    if run is None:
        return {}
    return {a.law.id: a.law for a in announced.announced(date.fromisoformat(run.period_end[:10]))}


def assign(run_id: int, rows: list[dict[str, Any]], today: str) -> Assign:
    """법령마다 b1이 정한 받는 고객사 → 고객사마다 AI가 중요한 법령만 남긴다."""
    from app.b1_select.law import customers as law_customers
    from app.b1_select.match.customers import load_customers, names
    from app.core.auto_report.ai_review import _profiles

    customers = load_customers()
    laws = _laws(run_id)
    alive = sorted(c.customer_id for c in customers)
    who: dict[str, set[str]] = {}
    staff: dict[str, set[str]] = {}
    wide: set[str] = set()  # b1이 받는 고객사를 못 정해 전체 고객사 중에서 AI가 고르는 법령
    for r in rows:
        lid = str(r["law_id"])
        law = laws.get(lid)
        who[lid] = set(law_customers.reannounce_to(run_id, law, customers)) if law else set()
        staff[lid] = {c for c, v in law_customers.staff_values(run_id, lid).items() if v}
        if not who[lid]:  # 12/11 HS: 재안내는 AI가 화주 키워드로 고른다 → 전체 고객사가 후보
            who[lid] = set(alive)
            wide.add(lid)
    everyone: set[str] = set().union(*who.values()) if who else set()
    profiles = {p["customer_id"]: p for p in _profiles(sorted(everyone))}
    name_map = names()
    keep: dict[str, set[str]] = {law_key(r.get("law_name")): set() for r in rows}
    picks: list[CustomerPick] = []
    used_ai = False
    for cid in sorted(everyone):
        mine = [r for r in rows if cid in who[str(r["law_id"])]]
        ids = [str(r["law_id"]) for r in mine]
        try:
            got = ai_pick(profiles.get(cid, {"customer_id": cid}), mine, today, name_map)
            used_ai = True
            chosen = [p.law_id for p in got]
            reason = " / ".join(f"{p.importance} {p.reason}".strip() for p in got if p.reason)
            by_ai = True
        except llm.AiError as e:
            # AI가 없으면 b1이 정한 고객사에만 넣는다. 전체 후보(wide) 법령은 담당자용 요약에만.
            chosen = [i for i in ids if i not in wide]
            reason, by_ai = f"AI를 쓰지 못해 b1이 정한 대로 넣음({e})", False
        chosen += [i for i in ids if cid in staff[i] and i not in chosen]  # 담당자가 넣은 것
        picks.append(
            CustomerPick(
                customer_id=cid,
                law_ids=[i for i in ids if i in chosen],
                dropped=[i for i in ids if i not in chosen],
                reason=reason,
                by_ai=by_ai,
            )
        )
        for r in mine:
            if str(r["law_id"]) in chosen:
                keep[law_key(r.get("law_name"))].add(cid)
    n_cust = sum(1 for p in picks if p.law_ids)
    how = "AI가 화주 키워드로 중요도를 보고 넣음" if used_ai else "b1이 정한 대로 넣음(AI 안 씀)"
    # 담당자용 요약에 넣는 법령: 한 고객사라도 받는 법령 + b1이 받는 고객사를 정하지 못한 법령
    # (b1 3단계 "둘 다 없으면 담당자용 요약에만"). 이번 주 새 개정이 없으면 재안내는 꼭 한다
    # (12/11 HS): AI가 모든 고객사에서 뺐어도 후보 전부를 담당자용 요약에 넣는다.
    used = [r for r in rows if keep.get(law_key(r.get("law_name"))) or str(r["law_id"]) in wide]
    if not used:
        used = list(rows)
    keys = {law_key(r.get("law_name")) for r in used}
    return Assign(
        rows=used,
        keep={k: sorted(keep.get(k, set())) for k in keys},
        customers=picks,
        by_ai=used_ai,
        reason=f"후보 {len(rows)}건 중 {len(used)}건 · 고객사 {n_cust}곳 · {how}",
    )


def narrow(
    saved: dict[str, Any], law_customers: dict[str, list[str]], id_names: dict[str, str]
) -> dict[str, list[str]]:
    """b2 보고서 조립용: b1 {법령 id: [고객사]}를 화주별 AI 결과 안으로 줄인다.

    재안내 글이 이 탭이 만든 그대로일 때만. id_names = {법령 id: 법령명} (재안내 법령).
    """
    keep = saved.get(KEEP)
    if not isinstance(keep, dict) or not saved.get("reannounce"):
        return law_customers
    if saved.get("reannounce") != saved.get(TEXT):
        return law_customers
    out = dict(law_customers)
    for lid, name in id_names.items():
        k = law_key(name)
        if lid in out and k in keep:
            allowed = set(keep[k])
            out[lid] = [c for c in out[lid] if c in allowed]
    return out
