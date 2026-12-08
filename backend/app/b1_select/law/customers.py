"""B1-13 법령 개정 → 관련 고객사 (12-07 기업 요청).

- AI 후보: 법령명·요지·조문·관련 식품유형을 고객사 판단 규칙(match/service.judge)에 넣는다.
  본문 식품유형 일치·담당자 키워드라 늘 '검토 필요'(medium)다. 후보는 저장하지 않고 볼 때마다 다시
  판단한다 (고객사 설정을 바꾸면 바로 반영).
- 담당자 값: [+ 고객사 추가]·[고객사 전체에 넣기]·[제외]·[다시 포함]은 data/b1_law_customers.json에
  {회차: {법령 id: {고객사 id: true|false}}}로 둔다 (가명 ID만, 커밋 안 함). customer_match 표는
  원문 항목(raw_item)에만 걸려 있어 쓰지 않는다 (DB는 PM만, AGENTS 5-2).
- 법령도 부적합처럼 고객사로 판정한다 (12-08 사용자 결정, classify/by_customer.label_from):
  ✔ 확정 고객사(담당자 추가)가 있으면 관련, AI 후보(△)만 있으면 검토 필요,
  없으면 "관련 고객사 없음".
- 메일(b2)로 넘기는 것: 기간 안 + 관련, 기간 밖 + [재안내 허용] + 관련인 법령만,
  담당자가 제외하지 않은 고객사(AI 후보 + 담당자 추가). 요지 [확인]은 더 이상 조건이 아니다
  (요지는 담당자 수정본이 있으면 그것, 없으면 AI 요약을 b2가 쓴다).
"""

import json
from pathlib import Path

from app.b1_select.classify.by_customer import label_from
from app.b1_select.law import notices, reannounce
from app.b1_select.match.customers import Customer, load_customers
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
from app.core.storage import local_db

MANUAL_REASON = "담당자가 직접 추가"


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


def _text(law: LawChange) -> str:
    # 담당자가 요지를 고쳐도 후보가 사라지지 않게 AI 요지와 확인한 요지를 둘 다 본다
    parts = [
        law.law_name,
        law.ai_summary,
        law.final_summary,
        law.articles,
        " ".join(law.related_food_types),
    ]
    return "\n".join(p for p in parts if p)


def judge_law(law: LawChange, customers: list[Customer]) -> list[CustomerMatch]:
    """AI 후보 (저장하지 않음). 법령에는 원산지·제조사가 없어 본문 식품유형·키워드 규칙만 맞는다."""
    info = ExtractedInfo(item_id=law.id)
    return judge(info, customers, Category.law_change, _text(law))


def matches(run_id: int, law: LawChange, customers: list[Customer]) -> list[CustomerMatch]:
    """AI 후보 + 담당자 값(final_matched). 담당자가 넣은 고객사는 후보가 없어도 줄을 만든다."""
    staff = staff_values(run_id, law.id)
    out: dict[str, CustomerMatch] = {m.customer_id: m for m in judge_law(law, customers)}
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
    return list(out.values())


def run_matches(run_id: int) -> list[CustomerMatch]:
    customers = load_customers()
    return [m for law in notices.live_laws(run_id) for m in matches(run_id, law, customers)]


def state(run_id: int, law: LawChange, customers: list[Customer]) -> Label:
    """관련(확정 고객사 있음) · 검토 필요(AI 후보만) · 무관(관련 고객사 없음)."""
    return label_from(matches(run_id, law, customers))[0]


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
    """b2용 {법령 id: [고객사 id]}. 메일로 가는 법령만, 담당자가 제외하지 않은 고객사."""
    customers = load_customers()
    out: dict[str, list[str]] = {}
    for law in notices.live_laws(run_id):
        if not to_mail(run_id, law, customers):
            continue
        on = [
            m.customer_id
            for m in matches(run_id, law, customers)
            if (m.final_matched if m.final_matched is not None else m.ai_matched)
        ]
        out[law.id] = sorted(on)
    return out
