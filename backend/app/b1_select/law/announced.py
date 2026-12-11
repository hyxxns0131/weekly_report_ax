"""B1-13 법령 안내 기록과 재안내 후보 (12-10 KHW 인수인계, SAMC 답 법령 1·2번).

재안내 후보 = 예전에 고객사에게 **안내한 적 있는** 법령 중, 시행일이
그 주 마감일 기준 **시행 6개월 전 ~ 시행 뒤 6개월** 안인 것.
(SAMC: 제조·선적·도착이 오래 걸려 6개월 전부터 알리고, 시행 뒤에도 6개월은 리마인더가 필요)

"안내함" 기록은 따로 저장하지 않고 그때그때 계산한다(DB 칸 없이, 마감을 풀면 저절로 빠지게).
- 마감한 주(= 그 주 메일을 다 예약함)의
  ⓐ 이번 주 새 법령(공포·고시가 그 주 기간 안): 담당자용 요약에는 늘 들어간다
  ⓑ 그 주에 [재안내]를 허용한 법령 (law/reannounce.py)
  ⓒ 그 주 메일 탭에 저장한 재안내 글에 「법령명」으로 적힌 법령 (b2 weekly_report.reannounce)
- 프로그램을 쓰기 전 과거 메일 10통에서 안내한 법령: config/b1/law_announced_seed.json

시행일을 모르는 법령(입법예고·업무 안내 등)은 빠뜨리지 않게 **안내한 날부터 6개월** 동안
"시행일 확인 필요"로 후보에 둔다 (12-11, 원칙 4 "애매하면 검토 필요").

메일로 가는 재안내 법령 목록(mail_laws): 이 주 [재안내 허용] 법령 + 저장한 재안내 글에
「법령명」으로 적힌 지난 법령(보고서 자동 생성이 고른 것 포함). 받는 고객사는 law/customers.py.

새 함수만 더한다. reannounce.items·allowed_ids, watch, result.in_period는 바꾸지 않는다
(보고서 자동 생성 탭 core/auto_report가 그대로 쓴다).
"""

import json
import re
from calendar import monthrange
from datetime import date

from pydantic import BaseModel

from app.b1_select.law import notices, reannounce, watch
from app.b1_select.law.summarize import tidy_excerpt
from app.b1_select.result import clean_articles, in_period
from app.core.config import REPO_ROOT
from app.core.schema import LawChange
from app.core.storage import local_db, repo

SEED_FILE = REPO_ROOT / "backend" / "config" / "b1" / "law_announced_seed.json"
BEFORE_MONTHS = 6  # 시행 6개월 전부터
AFTER_MONTHS = 6  # 시행 뒤 6개월까지 (시행일을 모르면 안내한 날 뒤 6개월까지)
SOON = "곧 시행"
DONE = "이미 시행"
UNDATED = "시행일 확인 필요"
_NAME = re.compile(r"「([^」]+)」")


class Announced(BaseModel):
    """안내한 법령 한 건 (가장 최근 안내 기준)."""

    law: LawChange  # 시드는 id "seed:{n}", 날짜·이름만
    week_label: str  # 마지막으로 안내한 주차
    how: str  # "새 법령" · "재안내" · "과거 메일"
    announced_on: date | None = None  # 마지막으로 안내한 날 (마감한 주의 마감일, 시드는 메일 날짜)


class Candidate(BaseModel):
    """메일 탭 재안내 고르기 목록 한 줄 (b2가 글 모양을 만든다)."""

    item: reannounce.ReannounceItem
    when: str  # "곧 시행" · "이미 시행" · "시행일 확인 필요"
    last_announced: str  # 마지막으로 안내한 주차
    how: str


def add_months(d: date, months: int) -> date:
    """달 단위 더하기·빼기. 그 달에 같은 날이 없으면 말일 (8/31 + 6개월 = 2/28)."""
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


def window(deadline: date) -> tuple[date, date]:
    """재안내 후보 시행일 범위: 마감일 - 6개월 ~ 마감일 + 6개월 (양 끝 포함)."""
    return add_months(deadline, -AFTER_MONTHS), add_months(deadline, BEFORE_MONTHS)


def _key(name: str | None) -> str:
    return "".join((name or "").split())


def seed() -> list[Announced]:
    try:
        data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out: list[Announced] = []
    for n, row in enumerate(data.get("laws", []), 1):
        try:
            law = LawChange(
                id=f"seed:{n}",
                law_name=row.get("law_name"),
                number=row.get("number"),
                promulgated_at=row.get("promulgated_at"),
                effective_at=row.get("effective_at"),
                source_url=row.get("source_url"),
            )
            on = date.fromisoformat(row["announced_on"]) if row.get("announced_on") else None
        except ValueError:
            continue
        out.append(
            Announced(
                law=law,
                week_label=str(row.get("announced_week", "")),
                how="과거 메일",
                announced_on=on,
            )
        )
    return out


def _text_names(run_id: int) -> list[str]:
    """그 주 메일 탭에 저장한 재안내 글의 「법령명」들 (글에 적힌 그대로, 처음 나온 순)."""
    text = (repo.get_report(run_id) or {}).get("reannounce") or ""
    return list(dict.fromkeys(_NAME.findall(str(text))))


def _saved_names(run_id: int) -> set[str]:
    """그 주 메일 탭에 저장한 재안내 글의 「법령명」들 (공백 없앤 이름)."""
    return {_key(m) for m in _text_names(run_id)}


def announced(before: date) -> list[Announced]:
    """마감일이 before보다 앞인 마감한 주에서 안내한 법령 + 시드. 같은 법령은 최근 안내 하나로."""
    found: dict[str, Announced] = {}
    by_name: dict[str, str] = {}

    def put(a: Announced) -> None:
        k = a.law.id
        found[k] = a  # 오래된 주부터 넣으므로 뒤가 이긴다(최근 안내)
        if a.law.law_name:
            by_name[_key(a.law.law_name)] = k

    for a in seed():
        put(a)
    known = watch._load()  # noqa: SLF001 - 한 번 본 법령 기록 (공개 법령 정보)
    runs = sorted(
        (r for r in local_db.list_runs() if r.closed_at and r.period_end[:10] < before.isoformat()),
        key=lambda r: r.period_end,
    )
    for r in runs:
        on = date.fromisoformat(r.period_end[:10])
        allowed = set(reannounce.allowed_ids(r.id))
        names = _saved_names(r.id)
        # live_laws는 시행 14일 밖 지난 법령을 숨기므로 저장된 목록을 그대로 본다
        for law in repo.list_law(r.id):
            if notices.is_notice(law):
                continue
            if in_period(law, r.period_start, r.period_end):
                put(Announced(law=law, week_label=r.week_label, how="새 법령", announced_on=on))
            elif law.id in allowed or _key(law.law_name) in names:
                put(Announced(law=law, week_label=r.week_label, how="재안내", announced_on=on))
        # 저장한 재안내 글에만 있고 그 주 목록에 없는 법령: 예전에 본 기록·시드에서 이름으로 찾는다
        for name in names:
            k = by_name.get(name) or next(
                (c.id for c in known.values() if _key(c.law_name) == name), None
            )
            if k is None:
                continue
            law = found[k].law if k in found else known[k]
            put(Announced(law=law, week_label=r.week_label, how="재안내", announced_on=on))
    return list(found.values())


def announced_in(r: local_db.RunRow) -> list[LawChange]:
    """그 주에 메일로 안내한 법령: 기간 안 새 법령 + 그 주 재안내 법령(mail_laws)."""
    new = [
        law
        for law in repo.list_law(r.id)
        if not notices.is_notice(law) and in_period(law, r.period_start, r.period_end)
    ]
    return new + mail_laws(r.id)


def _item(run_id: int, law: LawChange) -> reannounce.ReannounceItem:
    """메일 탭 재안내 한 줄 (reannounce.items와 같은 모양)."""
    return reannounce.ReannounceItem(
        law_id=law.id,
        title=reannounce.title(law),
        law_name=law.law_name,
        change_type=law.change_type,
        number=law.number,
        promulgated_at=law.promulgated_at,
        effective_at=law.effective_at,
        articles=clean_articles(law.articles),
        summary=reannounce.confirmed_summary(run_id, law),
        ai_summary=tidy_excerpt(law.ai_summary),
        source_url=law.source_url,
        text=reannounce.text(run_id, law),
        **reannounce._target(law.id),  # noqa: SLF001 - 대상 제품·조건 (b1 기록)
    )


def when(law: LawChange, deadline: date) -> str:
    if law.effective_at is None:
        return UNDATED
    return SOON if law.effective_at >= deadline else DONE


def mail_laws(run_id: int) -> list[LawChange]:
    """이 주 메일로 가는 재안내 법령: [재안내 허용] 법령 + 저장한 재안내 글에 이름이 적힌 지난 법령.

    글에만 있는 법령은 이 주 목록 → 안내 기록·시드 → 한 번 본 법령 기록 순으로 이름을 찾고,
    메일 탭이 글의 「법령명」으로 찾을 수 있게 법령명은 글에 적힌 그대로 둔다. 못 찾으면 뺀다
    (메일 탭은 모르는 법령을 모든 고객사에 넣는다 = 예전 그대로).
    """
    run = local_db.get_run(run_id)
    if run is None:
        return []
    here = repo.list_law(run_id)
    on = set(reannounce.allowed_ids(run_id))
    out = {
        law.id: law
        for law in here
        if law.id in on and not in_period(law, run.period_start, run.period_end)
    }
    have = {_key(x.law_name) for x in out.values()}
    pools: list[list[LawChange]] = [
        [x for x in here if not notices.is_notice(x)],
        [a.law for a in announced(date.fromisoformat(run.period_end[:10]))],
        list(watch._load().values()),  # noqa: SLF001 - 한 번 본 법령 기록 (공개 법령 정보)
    ]
    for name in _text_names(run_id):
        if _key(name) in have:
            continue
        law = next((x for pool in pools for x in pool if _key(x.law_name) == _key(name)), None)
        if law is None:
            continue
        out.setdefault(law.id, law.model_copy(update={"law_name": name}))
        have.add(_key(name))
    return list(out.values())


def mail_items(run_id: int) -> list[reannounce.ReannounceItem]:
    """메일 탭(b2)용 재안내 목록 = mail_laws를 reannounce.items 모양으로."""
    return [_item(run_id, law) for law in mail_laws(run_id)]


def candidates(run_id: int) -> list[Candidate]:
    """이 주의 재안내 후보.

    정렬: 곧 시행(가까운 순) → 이미 시행(최근 순) → 시행일 확인 필요(최근 안내 순).

    - 시행일이 있으면: 마감일 - 6개월 ~ 마감일 + 6개월 안.
    - 시행일이 없으면(입법예고·업무 안내 등): 안내한 날부터 6개월 동안 "시행일 확인 필요"로 둔다.
    - 이번 주 새 법령(이 주 기간에 공포·고시)은 선별 화면에서 안내하므로 뺀다.
    """
    run = local_db.get_run(run_id)
    if run is None:
        raise KeyError(run_id)
    deadline = date.fromisoformat(run.period_end[:10])
    lo, hi = window(deadline)
    this_week = {
        law.id
        for law in notices.live_laws(run_id)
        if in_period(law, run.period_start, run.period_end)
    }
    out: list[tuple[Candidate, date]] = []
    for a in announced(deadline):
        eff, on = a.law.effective_at, a.announced_on
        if a.law.id in this_week:
            continue
        if eff is not None:
            if not lo <= eff <= hi:
                continue
        elif on is None or not on <= deadline <= add_months(on, AFTER_MONTHS):
            continue
        cand = Candidate(
            item=_item(run_id, a.law),
            when=when(a.law, deadline),
            last_announced=a.week_label,
            how=a.how,
        )
        out.append((cand, eff or on or deadline))
    soon = sorted((x for x in out if x[0].when == SOON), key=lambda x: x[1])
    done = sorted((x for x in out if x[0].when == DONE), key=lambda x: x[1], reverse=True)
    undated = sorted((x for x in out if x[0].when == UNDATED), key=lambda x: x[1], reverse=True)
    return [c for c, _ in soon + done + undated]
