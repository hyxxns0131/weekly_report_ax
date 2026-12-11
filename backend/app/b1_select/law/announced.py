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

시행일을 모르는 법령(입법예고·업무 안내 등)은 **안내한 날부터 6개월** 동안 "시행일 확인 필요"로
후보에 둔다(12-11 KHW: 다시 넣기). 시행일이 정해지면 시행일 기준으로 바뀐다.
과거 메일의 재안내 제목(시드 mail_title)을 같이 돌려주고, 제목·법령명으로 찾을 수 있게 한다(q).

메일로 가는 재안내 법령 목록(mail_laws): 이 주 [재안내 허용] 법령 + 저장한 재안내 글의 법령 제목 줄
(`# 「법령명」 … 공포·고시 … 시행 …`, 보고서 자동 생성이 고른 것 포함).
받는 고객사는 law/customers.py.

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
AFTER_MONTHS = 6  # 시행 뒤 6개월까지
SOON = "곧 시행"
DONE = "이미 시행"
UNDATED = "시행일 확인 필요"
# 재안내 글의 법령 제목 줄 (b2 section2_law._LAW_HEAD와 같은 모양). 첫 「」가 법령명, 링크는 원문
_HEAD = re.compile(r"^#\s*\[?「([^」]+)」.*공포·고시 .*시행 ")
_URL = re.compile(r"\]\((https?://[^)\s]+)\)")


class Announced(BaseModel):
    """안내한 법령 한 건 (가장 최근 안내 기준)."""

    law: LawChange  # 시드는 id "seed:{n}", 날짜·이름만
    week_label: str  # 마지막으로 안내한 주차
    how: str  # "새 법령" · "재안내" · "과거 메일"
    announced_on: date | None = None  # 마지막으로 안내한 날 (마감한 주의 마감일, 시드는 메일 날짜)
    mail_title: str | None = None  # 과거 메일에 적힌 재안내 제목 (시드만)


class Candidate(BaseModel):
    """메일 탭 재안내 고르기 목록 한 줄 (b2가 글 모양을 만든다)."""

    item: reannounce.ReannounceItem
    when: str  # "곧 시행" · "이미 시행" · "시행일 확인 필요"
    last_announced: str  # 마지막으로 안내한 주차
    how: str
    mail_title: str | None = None  # 과거 메일에 적힌 재안내 제목 (시드만, 찾기용)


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
                mail_title=row.get("mail_title"),
            )
        )
    return out


def _text_heads(run_id: int) -> list[tuple[str, str | None, str]]:
    """그 주 저장한 재안내 글의 법령 제목 줄 → (법령명, 원문 링크, 줄). 요약 속 「」는 안 본다."""
    text = str((repo.get_report(run_id) or {}).get("reannounce") or "")
    out: dict[str, tuple[str | None, str]] = {}
    for ln in text.splitlines():
        m = _HEAD.match(ln.strip())
        if m and m.group(1) not in out:
            url = _URL.search(ln)
            out[m.group(1)] = (url.group(1) if url else None, ln.strip())
    return [(name, url, ln) for name, (url, ln) in out.items()]


_DAY = r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})"
_PROM = re.compile(r"공포·고시\s*" + _DAY)
_EFF = re.compile(r"시행\s*" + _DAY)
_KIND_NUM = re.compile(r"」\s*([^(\s]*)\s*\(\s*(?:([^·()]*?)\s*·\s*)?공포·고시")


def _day(m: re.Match[str] | None) -> date | None:
    if m is None:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def from_head(name: str, url: str | None, line: str) -> LawChange:
    """어느 목록에도 없는 재안내 법령: 제목 줄에 적힌 값(구분·번호·공포·시행·링크)으로 만든다.

    제목 줄은 보고서 자동 생성·메일 탭이 법제처 원문 값으로 쓴 것이라 그대로 믿는다.
    못 읽은 칸은 비워 둔다(화면 '확인 필요').
    """
    km = _KIND_NUM.search(line)
    kind, number = (km.group(1) or None, km.group(2) or None) if km else (None, None)
    return LawChange(
        id=f"text:{_key(name)}",
        law_name=name,
        change_type=kind,
        number=None if number in (None, "확인 필요") else number,
        promulgated_at=_day(_PROM.search(line)),
        effective_at=_day(_EFF.search(line)),
        source_url=url,
    )


def _saved_names(run_id: int) -> set[str]:
    """그 주 메일 탭에 저장한 재안내 글의 법령명들 (공백 없앤 이름)."""
    return {_key(name) for name, _, _ in _text_heads(run_id)}


def announced(before: date) -> list[Announced]:
    """마감일이 before보다 앞인 마감한 주에서 안내한 법령 + 시드. 같은 법령은 최근 안내 하나로."""
    found: dict[str, Announced] = {}
    by_name: dict[str, str] = {}

    def put(a: Announced) -> None:
        """같은 개정이 다른 id로 이미 있으면(시드 "seed:n" ↔ DB "law:…") 예전 것을 지운다 (KHW).

        같은 개정 = 이름이 같고 시행일이 같거나 한쪽이 없음. 시행일이 다르면 다른 개정이라 둘 다
        둔다 (예: GMO 표시기준 12/4 시행 · 12/31 시행).
        """
        k, name, eff = a.law.id, _key(a.law.law_name), a.law.effective_at
        if name:
            for old in [
                i
                for i, x in found.items()
                if i != k
                and _key(x.law.law_name) == name
                and (x.law.effective_at is None or eff is None or x.law.effective_at == eff)
            ]:
                found.pop(old)
            by_name[name] = k
        found[k] = a  # 오래된 주부터 넣으므로 뒤가 이긴다(최근 안내)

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
        # live_laws는 이번 주 공포가 아닌 지난 법령을 숨기므로 저장된 목록을 그대로 본다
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


def _found(a: Announced, q: str) -> bool:
    """제목 찾기: 법령명이나 과거 메일 제목에 q가 있는가 (띄어쓰기·가운뎃점 무시)."""

    def norm(s: str | None) -> str:
        return "".join((s or "").replace("·", "").replace("ㆍ", "").split())

    return norm(q) in norm(a.law.law_name) or norm(q) in norm(a.mail_title)


def mail_laws(run_id: int) -> list[LawChange]:
    """이 주 메일로 가는 재안내 법령: [재안내 허용] 법령 + 저장한 재안내 글의 법령 제목 줄.

    글에만 있는 법령은 원문 링크 → 법령명 순으로 이 주 목록 → 안내 기록·시드 → 다른 주 목록 →
    한 번 본 법령 기록에서 찾는다. 못 찾으면 이름·링크만 든 법령(id "text:{이름}")으로 둔다.
    메일 탭이 글의 「법령명」으로 찾을 수 있게 법령명은 글에 적힌 그대로 둔다.
    (목록에서 빠지면 메일 탭이 모든 고객사 메일에 넣는다 — 12-11 고친 문제)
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
    heads = _text_heads(run_id)
    if not heads:
        return list(out.values())
    others = sorted(
        (r for r in local_db.list_runs() if r.id != run_id), key=lambda r: r.id, reverse=True
    )
    pool = [
        *here,
        *(a.law for a in announced(date.fromisoformat(run.period_end[:10]))),
        *(x for r in others for x in repo.list_law(r.id)),
        *watch._load().values(),  # noqa: SLF001 - 한 번 본 법령 기록 (공개 법령 정보)
    ]
    pool = [x for x in pool if not notices.is_notice(x)]
    for name, url, line in heads:
        if _key(name) in have:
            continue
        law = next((x for x in pool if url and x.source_url == url), None) or next(
            (x for x in pool if _key(x.law_name) == _key(name)), None
        )
        if law is None:
            law = from_head(name, url, line)
        out.setdefault(law.id, law.model_copy(update={"law_name": name}))
        have.add(_key(name))
    return list(out.values())


def mail_items(run_id: int) -> list[reannounce.ReannounceItem]:
    """메일 탭(b2)용 재안내 목록 = mail_laws를 reannounce.items 모양으로."""
    return [_item(run_id, law) for law in mail_laws(run_id)]


def candidates(run_id: int, q: str | None = None) -> list[Candidate]:
    """이 주의 재안내 후보.

    정렬: 곧 시행(가까운 순) → 이미 시행(최근 순) → 시행일 확인 필요(최근 안내 순).
    - 시행일이 마감일 - 6개월 ~ 마감일 + 6개월 안 (양 끝 포함).
    - 시행일이 없으면(확인 필요·입법예고): 안내한 날부터 6개월 동안 "시행일 확인 필요"로 둔다.
    - 이번 주 새 법령(이 주 기간에 공포·고시)은 선별 화면에서 안내하므로 뺀다.
    - q가 있으면 법령명·과거 메일 제목에 q가 든 것만.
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
        if a.law.id in this_week or (q and not _found(a, q)):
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
            mail_title=a.mail_title,
        )
        out.append((cand, eff or on or deadline))
    soon = sorted((x for x in out if x[0].when == SOON), key=lambda x: x[1])
    done = sorted((x for x in out if x[0].when == DONE), key=lambda x: x[1], reverse=True)
    undated = sorted((x for x in out if x[0].when == UNDATED), key=lambda x: x[1], reverse=True)
    return [c for c, _ in soon + done + undated]
