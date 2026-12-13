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
- 12-12: 보고 기간 안 법령의 △ 고객사 후보도 AI가 정한다(프롬프트 auto_review_law.v1).
  값은 b1 law/customers.set_ai로 남기고(담당자 값이 늘 우선), 대상 제품이 '확인 필요'인 법령은
  AI가 정하지 않고 멈춘다(원문을 봐야 해서).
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
LAW_PROMPT_VERSION = "auto_review_law.v1"
LAW_PROMPT = REPO_ROOT / "backend" / "prompts" / "core" / f"{LAW_PROMPT_VERSION}.md"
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


class _AiLawOut(BaseModel):
    customers: list[_AiCustomer] = Field(default_factory=list)


class ReviewResult(BaseModel):
    decided: int = 0  # AI가 정한 항목 수
    relevant: int = 0
    irrelevant: int = 0
    failed: int = 0  # AI가 못 정해 '검토 필요'로 남은 항목
    laws: int = 0  # AI가 △ 고객사를 정한 법령 수
    unclear_laws: list[str] = Field(default_factory=list)  # 대상 제품 확인 필요라 못 정한 법령
    message: str = ""


class FallbackResult(BaseModel):
    items: int = 0  # AI가 못 정해 관련으로 둔 항목
    customers: int = 0  # 관련으로 둔 △ 고객사 (항목·법령)
    laws: int = 0  # 대상 제품을 '확인 필요'로 적고 넘긴 법령
    message: str = ""


FALLBACK_WHY = "자동 생성: AI가 정하지 못해 관련으로 둠, 원문 확인 권장"
FALLBACK_TARGET = "확인 필요 (원문에서 대상 제품을 찾지 못함, 원문 보기로 확인)"
FALLBACK_BY = "자동 생성(AI 대신)"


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
    if sel is None:
        return None
    if sel.final_label is not None:
        # 담당자가 관련으로 정한 항목: 라벨은 그대로, △ 고객사만 AI가 정했는지 본다 (12-13 HS)
        from app.b1_select.classify.by_customer import pending
        from app.b1_select.match.customers import known

        left = pending(known(repo.list_matches_for_item(item_id)))
        return Label.review_needed if left else sel.final_label
    sel.ai_label = Label(out.label)
    sel.ai_reason = f"{sel.ai_reason.split(AI_MARK)[0]}{AI_MARK}{out.reason or out.label})"
    repo.save_selection(sel, prompt_version=PROMPT_VERSION)
    return sel.ai_label


def _law_user(law: Any, pending_ids: list[str], names: masking.NameMap) -> str:
    from app.b1_select.law import targets

    t = targets.get(law.id)
    data: dict[str, Any] = {
        "law": {
            "law_name": law.law_name,
            "summary": law.final_summary or law.ai_summary,
            "articles": (law.articles or "")[:BODY_CHARS],
            "target_products": t.products,
            "related_food_types": law.related_food_types,
        },
        "candidate_customers": _profiles(pending_ids),
    }
    return masking.mask(json.dumps(data, ensure_ascii=False), names)


def _ask_law(user: str) -> _AiLawOut:
    system = LAW_PROMPT.read_text(encoding="utf-8")
    for _ in range(2):  # 형식이 틀리면 1번만 다시 (AGENTS.md 7장 2)
        try:
            return _AiLawOut.model_validate(llm.call_json(system, user, LAW_PROMPT_VERSION))
        except ValidationError:
            continue
    raise llm.AiError("AI 결과 형식 오류")


def review_laws(run_id: int, res: ReviewResult, name_map: masking.NameMap) -> None:
    """보고 기간 안 법령의 △ 고객사 후보를 AI가 정한다.

    12-12, b1 result.laws_unconfirmed와 같은 기준."""
    from app.b1_select.classify.by_customer import pending
    from app.b1_select.law import customers as law_customers
    from app.b1_select.law import notices, targets
    from app.b1_select.match.customers import known
    from app.b1_select.result import in_period
    from app.core.storage import local_db

    run = local_db.get_run(run_id)
    if run is None:
        return
    customers = law_customers.load_customers()
    for law in notices.live_laws(run_id):
        if not in_period(law, run.period_start, run.period_end):
            continue
        if law_customers.state(run_id, law, customers) != Label.review_needed:
            continue
        rows = known(law_customers.matches(run_id, law, customers))
        maybe = [m.customer_id for m in pending(rows)]
        if maybe:
            try:
                out = _ask_law(_law_user(law, maybe, name_map))
            except llm.AiError as e:
                res.failed += 1
                res.message = f"AI를 쓰지 못한 항목이 있어요: {e}"
                continue
            said = {c.customer_id: c for c in out.customers}
            values: dict[str, tuple[bool, str]] = {}
            for cid in maybe:
                got = said.get(cid)
                values[cid] = (got.related if got else True, got.reason if got else "")
            law_customers.set_ai(run_id, law.id, values)
        if law_customers.state(run_id, law, customers) == Label.review_needed:
            # △를 다 정해도 대상 제품이 '확인 필요'면 사람이 원문을 봐야 한다
            if targets.get(law.id).unclear:
                res.unclear_laws.append(law.law_name or law.id)
            res.failed += 1
            continue
        res.laws += 1


def review(run_id: int) -> ReviewResult:
    """이 회차에서 담당자가 정하지 않은 '검토 필요'(△ 후보 포함)를 AI가 정한다."""
    from app.b1_select.classify.by_customer import pending
    from app.b1_select.match.customers import known, names

    res = ReviewResult()
    todo: list[tuple[str, list[str]]] = []
    for raw in repo.list_raw(run_id):
        sel = repo.get_selection(raw.id)
        if sel is None:
            continue
        maybe = [m.customer_id for m in pending(known(repo.list_matches_for_item(raw.id)))]
        if sel.final_label is not None:
            # 담당자가 관련으로 정한 뒤 새로 생긴 △ 고객사도 남기지 않는다 (12-13 HS).
            # b1 review_left가 이것도 '검토 필요'로 세기 때문. 라벨은 바꾸지 않는다.
            if sel.final_label == Label.relevant and maybe:
                todo.append((raw.id, maybe))
            continue
        label = sel.ai_label
        if label == Label.review_needed or (label == Label.relevant and maybe):
            todo.append((raw.id, maybe))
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
    review_laws(run_id, res, name_map)
    if res.unclear_laws:
        names_txt = ", ".join(res.unclear_laws[:3])
        res.message = (
            f"법령 대상 제품 확인 필요: {names_txt} (법령 개정 탭에서 대상 제품을 적어 주세요)"
        )
    elif not res.message:
        if not todo and not res.laws:
            res.message = "AI가 정할 '검토 필요'가 없어요"
        else:
            res.message = f"AI가 {res.decided}건 정함 (관련 {res.relevant} · 무관 {res.irrelevant})"
            if res.laws:
                res.message += f" · 법령 {res.laws}건 고객사 정함"
    return res


def fallback(run_id: int) -> FallbackResult:
    """AI가 정하고도 남은 '검토 필요'를 자동 생성 탭에서만 마저 정한다 (12-13 HS 결정).

    자동 생성 탭은 '검토 필요'에서 멈추면 안 된다 → [Gmail 임시보관함에 넣기]까지 바로 가야 한다.
    AI가 꺼졌거나 실패했거나 애매해 남은 것은 누락 방지(AGENTS.md 원칙 4)로 '관련'으로 둔다.
    - 항목: ai_label=관련, △ 고객사 ai_matched=True. 담당자 값(final_*)은 건드리지 않는다.
    - 법령: △ 고객사는 관련(set_ai). 대상 제품이 '확인 필요'면 대상 제품 칸에 그 문구를 적어
      메일에 '확인 필요'로 나가게 한다(근거 없이 지어내지 않음, 원칙 2).
      담당자가 나중에 고치면 그 값을 쓴다.
    이유 문구에 AI_MARK를 넣어 b1 규칙 다시 판단(rejudge)에도 남는다.
    """
    from app.b1_select.classify.by_customer import pending, relabel
    from app.b1_select.law import customers as law_customers
    from app.b1_select.law import notices, targets
    from app.b1_select.match.customers import known
    from app.b1_select.result import in_period
    from app.core.storage import local_db

    res = FallbackResult()
    mark = f"{AI_MARK}{FALLBACK_WHY})"
    for raw in repo.list_raw(run_id):
        sel = repo.get_selection(raw.id)
        if sel is None or sel.final_label == Label.irrelevant:
            continue
        label = sel.final_label or sel.ai_label
        left = pending(known(repo.list_matches_for_item(raw.id)))
        if label != Label.review_needed and not (label == Label.relevant and left):
            continue
        for m in left:
            m.ai_matched, m.confidence = True, Confidence.high
            m.reason = f"{m.reason.split(AI_MARK)[0]}{mark}"
            repo.save_match(m)
            res.customers += 1
        if sel.final_label is None:
            relabel(raw.id)
            sel = repo.get_selection(raw.id)
            if sel is not None and sel.ai_label != Label.relevant:
                sel.ai_label = Label.relevant
                sel.ai_reason = f"{sel.ai_reason.split(AI_MARK)[0]}{mark}"
                repo.save_selection(sel, prompt_version=PROMPT_VERSION)
        res.items += 1

    run = local_db.get_run(run_id)
    if run is not None:
        customers = law_customers.load_customers()
        for law in notices.live_laws(run_id):
            if not in_period(law, run.period_start, run.period_end):
                continue
            if law_customers.state(run_id, law, customers) != Label.review_needed:
                continue
            rows = known(law_customers.matches(run_id, law, customers))
            maybe = [m.customer_id for m in pending(rows)]
            if maybe:
                law_customers.set_ai(run_id, law.id, {c: (True, FALLBACK_WHY) for c in maybe})
                res.customers += len(maybe)
            if law_customers.state(run_id, law, customers) == Label.review_needed:
                t = targets.get(law.id)
                if t.unclear:
                    targets.save(law.id, FALLBACK_TARGET, t.conditions, FALLBACK_BY)
                    res.laws += 1

    parts = []
    if res.items:
        parts.append(f"항목 {res.items}건")
    if res.laws:
        parts.append(f"법령 {res.laws}건(대상 제품 확인 필요)")
    if parts:
        res.message = f"AI가 못 정한 {' · '.join(parts)}을 관련으로 두고 넘어감 (원문 확인 권장)"
    return res
