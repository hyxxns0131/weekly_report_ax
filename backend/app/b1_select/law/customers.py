"""B1-13 법령 개정 → 관련 고객사 (12-07 기업 요청).

- AI 후보: 법령명·요지·조문·관련 식품유형을 고객사 판단 규칙(match/service.judge)에 넣는다.
  본문 식품유형 일치·담당자 키워드라 늘 '검토 필요'(medium)다. 후보는 저장하지 않고 볼 때마다 다시
  판단한다 (고객사 설정을 바꾸면 바로 반영).
- 12-10: 마감한 주는 다시 판단하지 않는다(b1_select/closed.py). 열린 주에서 판단할 때마다 결과를
  data/b1_law_customers_kept.json에 {회차: {법령 id: [판단]}}으로 남기고, 마감한 주는 그 값을 쓴다
  (= 마감 전 마지막으로 본 값, 메일에 들어간 값).
- 담당자 값: [+ 고객사 추가]·[고객사 전체에 넣기]·[제외]·[다시 포함]은 data/b1_law_customers.json에
  {회차: {법령 id: {고객사 id: true|false}}}로 둔다 (가명 ID만, 커밋 안 함). customer_match 표는
  원문 항목(raw_item)에만 걸려 있어 쓰지 않는다 (DB는 PM만, AGENTS 5-2).
- 법령도 부적합처럼 고객사로 판정한다 (12-08 사용자 결정, classify/by_customer.label_from):
  ✔ 확정 고객사(담당자 추가)가 있으면 관련, AI 후보(△)만 있으면 검토 필요,
  없으면 "관련 고객사 없음".
- 12-09: 관련 고객사가 있는데 대상 제품이 '확인 필요'(law/targets.py)면 검토 필요.
  관련 고객사가 없으면 대상 제품과 상관없이 "관련 고객사 없음".
- 메일(b2)로 넘기는 것: 기간 안 + 관련, 기간 밖 + [재안내 허용] + 관련인 법령만,
  담당자가 제외하지 않은 고객사(AI 후보 + 담당자 추가). 요지 [확인]은 더 이상 조건이 아니다
  (요지는 담당자 수정본이 있으면 그것, 없으면 AI 요약을 b2가 쓴다).
- 12-12: 보고서 자동 생성 탭(core/auto_report/ai_review)이 △ 후보를 AI로 정한 값은
  data/b1_law_customers_ai.json에 {회차: {법령 id: {고객사 id: {"matched": bool, "reason": str}}}}로
  둔다. △ 후보(신뢰도 중간)에만 덮어 ai_matched·신뢰도 high로 바꾸고, 담당자 값이 늘 우선이다.
"""

import json
import re
from pathlib import Path

from app.b1_select import closed
from app.b1_select.classify.by_customer import label_from
from app.b1_select.food_type.hierarchy import DEMO_LEVEL, ancestors
from app.b1_select.law import announced, notices, reannounce, targets
from app.b1_select.match.customers import Customer, live_ids, load_customers
from app.b1_select.match.service import judge
from app.b1_select.result import in_period
from app.core.config import get_settings
from app.core.schema import (
    Category,
    Confidence,
    CustomerMatch,
    ExtractedInfo,
    Label,
    LawChange,
    MatchRule,
)
from app.core.storage import law_sent, local_db

MANUAL_REASON = "담당자가 직접 추가"
AI_MARK = " (AI 판단: "


def _file() -> Path:
    return get_settings().data_dir / "b1_law_customers.json"


def _load() -> dict[str, dict[str, dict[str, bool]]]:
    try:
        raw = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def staff_values(run_id: int, law_id: str) -> dict[str, bool]:
    return dict(_load().get(str(run_id), {}).get(law_id, {}))


def set_staff(run_id: int, law_id: str, customer_ids: list[str], matched: bool) -> None:
    data = _load()
    laws = data.setdefault(str(run_id), {})
    values = laws.setdefault(law_id, {})
    for cid in customer_ids:
        values[cid] = matched
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _ai_file() -> Path:
    return get_settings().data_dir / "b1_law_customers_ai.json"


def _ai_load() -> dict[str, dict[str, dict[str, dict[str, object]]]]:
    try:
        raw = json.loads(_ai_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def ai_values(run_id: int, law_id: str) -> dict[str, tuple[bool, str]]:
    """자동 생성 탭 AI가 △ 후보를 정한 값 {고객사 id: (관련 여부, 사유)}."""
    rows = _ai_load().get(str(run_id), {}).get(law_id, {})
    return {
        cid: (bool(v.get("matched")), str(v.get("reason") or ""))
        for cid, v in rows.items()
        if isinstance(v, dict)
    }


def set_ai(run_id: int, law_id: str, values: dict[str, tuple[bool, str]]) -> None:
    data = _ai_load()
    laws = data.setdefault(str(run_id), {})
    cur = laws.setdefault(law_id, {})
    for cid, (matched, reason) in values.items():
        cur[cid] = {"matched": matched, "reason": reason}
    f = _ai_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _text(law: LawChange) -> str:
    # 담당자가 요지를 고쳐도 후보가 사라지지 않게 AI 요지와 확인한 요지를 둘 다 본다.
    # 대상 제품(AI 초안·담당자 수정본)도 넣어 고객사 키워드와 맞춘다 (12-09)
    t = targets.get(law.id)
    parts = [
        law.law_name,
        law.ai_summary,
        law.final_summary,
        law.articles,
        " ".join(law.related_food_types),
        t.products if t.products != targets.ALL_FOODS else "",
        t.ai_products if t.ai_products != targets.ALL_FOODS else "",
    ]
    return "\n".join(p for p in parts if p)


def _names(products: str) -> list[str]:
    return [x.strip() for x in re.split(r"[,，、·/]", products) if x.strip()]


def products_of(law: LawChange, customer: Customer) -> list[str]:
    """이 법령에 걸리는 고객사 품목 키워드 (12-09, 카드 '대상 제품: A사 물엿 (당류, 식용유지류)').
    대상 제품과 같거나, 대상 제품이 그 키워드의 상위 유형이거나, 법령 본문에 그대로 나온 것."""
    t = targets.get(law.id)
    wanted = {_squash(n) for n in _names(t.products)} - {_squash(targets.ALL_FOODS)}
    text = _squash(_text(law))
    out: list[str] = []
    for k in customer.keywords:
        kw = k.food_type
        if not kw or kw in out:
            continue
        ups = {_squash(u) for u, lv in ancestors(kw).items() if lv < DEMO_LEVEL}
        if _squash(kw) in wanted or ups & wanted or (len(kw) >= 2 and _squash(kw) in text):
            out.append(kw)
    return out


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def judge_law(law: LawChange, customers: list[Customer]) -> list[CustomerMatch]:
    """AI 후보 (저장하지 않음). 법령에는 원산지·제조사가 없어 본문 식품유형·키워드 규칙만 맞는다."""
    info = ExtractedInfo(item_id=law.id)
    return judge(info, customers, Category.law_change, _text(law))


def _kept_file() -> Path:
    return get_settings().data_dir / "b1_law_customers_kept.json"


def _kept() -> dict[str, dict[str, list[dict[str, object]]]]:
    try:
        raw = json.loads(_kept_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _keep(run_id: int, law_id: str, rows: list[CustomerMatch]) -> None:
    """열린 주의 판단을 남긴다. 바뀐 때만 쓴다."""
    data = _kept()
    new = [m.model_dump(mode="json") for m in rows]
    if data.get(str(run_id), {}).get(law_id) == new:
        return
    data.setdefault(str(run_id), {})[law_id] = new
    f = _kept_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def matches(run_id: int, law: LawChange, customers: list[Customer]) -> list[CustomerMatch]:
    """AI 후보 + 담당자 값(final_matched). 담당자가 넣은 고객사는 후보가 없어도 줄을 만든다.
    마감한 주는 마감 전 마지막 값 (12-10)."""
    is_closed = closed.is_closed(run_id)
    if is_closed:
        rows = _kept().get(str(run_id), {}).get(law.id)
        if rows is not None:
            return [CustomerMatch.model_validate(r) for r in rows]
    staff = staff_values(run_id, law.id)
    # 마감한 주는 지운 고객사도 숨기지 않는다 (번호를 다시 쓰지 않아 늘 같은 회사)
    ids = None if is_closed else live_ids(customers)
    if ids is not None:  # 지운 고객사에 담당자가 정한 값은 뺀다 (12-09)
        staff = {cid: v for cid, v in staff.items() if cid in ids}
    out: dict[str, CustomerMatch] = {m.customer_id: m for m in judge_law(law, customers)}
    # 자동 생성 탭 AI가 정한 △ 후보 (12-12). 담당자 값은 아래에서 final_matched로 늘 우선
    for cid, (related, why) in ai_values(run_id, law.id).items():
        m = out.get(cid)
        if m is None or m.confidence != Confidence.medium:
            continue
        m.ai_matched = related
        m.confidence = Confidence.high
        m.reason = f"{m.reason}{AI_MARK}{why or ('관련' if related else '무관')})"
    for cid in staff:
        out.setdefault(
            cid,
            CustomerMatch(
                item_id=law.id,
                customer_id=cid,
                ai_matched=False,
                rule=MatchRule.food_type_only,
                confidence=Confidence.medium,
                reason=MANUAL_REASON,
            ),
        )
    for cid, m in out.items():
        if cid in staff:
            m.final_matched = staff[cid]
    rows = list(out.values())
    if not is_closed:
        _keep(run_id, law.id, rows)
    return rows


def run_matches(run_id: int) -> list[CustomerMatch]:
    customers = load_customers()
    return [m for law in notices.live_laws(run_id) for m in matches(run_id, law, customers)]


def state(run_id: int, law: LawChange, customers: list[Customer]) -> Label:
    """관련(확정 고객사 있음) · 검토 필요(AI 후보만, 또는 대상 제품 확인 필요) ·
    무관(관련 고객사 없음)."""
    label = label_from(matches(run_id, law, customers))[0]
    if label == Label.relevant and targets.get(law.id).unclear:
        return Label.review_needed
    return label


def to_mail(run_id: int, law: LawChange, customers: list[Customer] | None = None) -> bool:
    """메일로 가는 법령: 관련 고객사가 있고, 기간 안이거나 기간 밖이면 [재안내 허용]한 것."""
    run = local_db.get_run(run_id)
    if run is None:
        return False
    if state(run_id, law, customers or load_customers()) != Label.relevant:
        return False
    if in_period(law, run.period_start, run.period_end):
        return True
    return law.id in reannounce.allowed_ids(run_id)


def for_mail(run_id: int) -> dict[str, list[str]]:
    """b2용 {법령 id: [고객사 id]}. 메일로 가는 법령만, 담당자가 제외하지 않은 고객사.

    12-09: 관련 고객사가 없는 이번 주 법령은 빈 목록으로 넣는다. 담당자용 요약에는 들어가고
    (result.py), 고객사 메일에서는 빠진다. b2는 이 목록에 없는 법령을 모든 고객사에 넣으므로
    (누락 방지) 빈 목록이 꼭 있어야 한다."""
    customers = load_customers()
    run = local_db.get_run(run_id)
    out: dict[str, list[str]] = {}
    for law in notices.live_laws(run_id):
        if not to_mail(run_id, law, customers):
            alone = (
                run is not None
                and in_period(law, run.period_start, run.period_end)
                and state(run_id, law, customers) == Label.irrelevant
            )
            if alone:
                out[law.id] = []
            continue
        on = [
            m.customer_id
            for m in matches(run_id, law, customers)
            if (m.final_matched if m.final_matched is not None else m.ai_matched)
        ]
        out[law.id] = sorted(on)
    for law in announced.mail_laws(run_id):
        out[law.id] = reannounce_to(run_id, law, customers)
    return out


def _matched(rows: list[CustomerMatch]) -> set[str]:
    return {
        m.customer_id
        for m in rows
        if (m.final_matched if m.final_matched is not None else m.ai_matched)
    }


def sent_before(run_id: int, law: LawChange) -> set[str]:
    """이 법령을 예전에 받은 고객사: 이 주보다 앞의 마감한 주에서 메일로 보낸 값 (12-11).

    마감 전 마지막 판단(b1_law_customers_kept.json)에서 같은 법령(같은 id 또는 같은 이름)의
    관련 고객사를 모은다. 그 주에 메일로 간 법령(기간 안이거나 [재안내 허용]·재안내 글)만 센다.
    프로그램을 쓰기 전에 안내한 법령은 기록이 없어 빈 집합.
    Supabase law_sent(팀 공유 기록, 이 주차보다 앞 주)에 받은 고객사도 더한다 (12-11).
    """
    run = local_db.get_run(run_id)
    if run is None:
        return set()
    kept = _kept()
    key = "".join((law.law_name or "").split())
    out: set[str] = set()
    for r in local_db.list_runs():
        if not r.closed_at or r.period_end[:10] >= run.period_start[:10]:
            continue
        sent = {
            x.id
            for x in announced.announced_in(r)
            if x.id == law.id or "".join((x.law_name or "").split()) == key
        }
        for law_id in sent:
            rows = kept.get(str(r.id), {}).get(law_id) or []
            out |= _matched([CustomerMatch.model_validate(x) for x in rows])
            out |= {c for c, v in _load().get(str(r.id), {}).get(law_id, {}).items() if v}
    # 팀이 같이 보는 Supabase 기록(law_sent)도 더한다 (12-11 HS: PC가 달라도 같은 정보)
    out |= law_sent.received(law.law_name, law.id, run.week_label)
    return out


def reannounce_to(run_id: int, law: LawChange, customers: list[Customer]) -> list[str]:
    """재안내 법령을 받을 고객사 (12-11 사용자 결정).

    1) 예전에 받은 고객사 (sent_before)
    2) 기록이 없으면 지금 키워드로 판단한 관련 고객사 (담당자가 메일 승인 전에 확인)
    3) 둘 다 없으면 빈 목록 → 고객사 메일에는 넣지 않고 담당자용 요약에만
    담당자가 이 주에 [제외]한 고객사는 빼고, 직접 넣은 고객사는 더한다. 지운 고객사는 뺀다.
    """
    staff = staff_values(run_id, law.id)
    ids = sent_before(run_id, law) or _matched(matches(run_id, law, customers))
    ids |= {c for c, v in staff.items() if v}
    ids -= {c for c, v in staff.items() if v is False}
    alive = None if closed.is_closed(run_id) else live_ids(customers)
    if alive is not None:
        ids &= alive
    return sorted(ids)
