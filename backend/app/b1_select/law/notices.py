"""B1-05 → B1-13·14 식약처 공지를 📜 법령 묶음으로 (12-08 사용자 결정).

식약처 공지(source mfds_notice: 정보마루 제개정고시 + 식약처 공고)는 항목 카드가 아니라
법령 개정 항목(LawChange)으로 보인다.
- id는 원문 항목 id 그대로 → AI 요약(law/ai_summary.py)·고객사 판단(law/customers.py)을 같이 쓴다.
- 법령명은 제목의 「」 안, 공포·고시일은 게시일. 시행일·번호는 공지에서 확실히 못 읽으므로
  None("확인 필요")으로 둔다(AGENTS 0-6). 시행일이 없으면 이번 주 법령(기간 안)으로 본다.
- 법제처에 같은 법령명이 이번 주에 있으면 공지는 따로 두지 않고 법제처 항목에
  "식약처 공지에도 있음"(crosscheck match)을 단다. 한쪽에만 있으면 메모만 단다.
- 담당자가 공지를 [✖ 무관으로] 옮기면(원문 항목 선별 = 무관) 법령 묶음에서 빠지고
  자료 선별의 ✖ 무관 묶음에 카드로 보인다. [✔ 관련으로] 옮기면 다시 법령 묶음으로 온다.
"""

import re
from collections.abc import Callable
from datetime import date

from app.b1_select.law import new_in_force
from app.core.schema import Crosscheck, Label, LawChange, RawItem, Source
from app.core.storage import local_db, repo

SOURCE = Source.mfds_notice
KIND = "식약처 공지"
NAME = re.compile(r"「([^」]+)」")
CHANGE_TYPES = ("행정예고", "전부개정", "일부개정", "제정", "폐지")
NOTE_BOTH = "식약처 공지에도 있음"
NOTE_ONLY = "식약처 공지에만 있음 · 시행일·번호는 원문 확인"
NOTE_API_ONLY = "식약처 공지에는 없음"
# 한쪽에만 있는 것은 메모만 남기고 상태는 not_checked로 둔다. api_only·notice_only는 현황이
# "대조 불일치"로 세어 법령 단계가 끝나지 않고 메일 탭이 잠긴다(core local_db law_mismatch).
# 공지는 법령 일부만 다루므로 한쪽에만 있는 것은 이상이 아니다.


def is_notice(law: LawChange) -> bool:
    return law.kind == KIND


def law_name(title: str) -> str:
    m = NAME.search(title)
    return (m.group(1) if m else title).strip()


def change_type(title: str) -> str | None:
    return next((t for t in CHANGE_TYPES if t in title), None)


def from_raw(raw: RawItem) -> LawChange:
    return LawChange(
        id=raw.id,
        law_name=law_name(raw.title),
        kind=KIND,
        change_type=change_type(raw.title),
        promulgated_at=raw.posted_at,
        ai_summary=raw.body or None,
        source_url=raw.url,
        crosscheck=Crosscheck.not_checked,
        crosscheck_note=NOTE_ONLY,
    )


def _label(item_id: str) -> Label | None:
    sel = repo.get_selection(item_id)
    return (sel.final_label or sel.ai_label) if sel else None


def raw_notices(run_id: int) -> list[RawItem]:
    return [r for r in repo.list_raw(run_id) if r.source == SOURCE]


def merge(laws: list[LawChange], notices: list[RawItem]) -> list[LawChange]:
    """법제처 등에서 고른 법령 + 공지. 같은 법령명이면 공지는 대조 표시만 남긴다 (B1-14)."""
    by_name = {c.law_name: c for c in laws if c.law_name}
    out = list(laws)
    for raw in notices:
        n = from_raw(raw)
        same = by_name.get(n.law_name)
        if same is not None:
            same.crosscheck = Crosscheck.match
            same.crosscheck_note = NOTE_BOTH
            continue
        out.append(n)
    return out


def dropped(law: LawChange) -> bool:
    """담당자(또는 AI)가 무관으로 정한 공지는 법령 묶음에서 뺀다."""
    return is_notice(law) and _label(law.id) == Label.irrelevant


def _fits_rule(run_id: int) -> Callable[[LawChange], bool]:
    """지금 고르는 기준(새 안내 = 공포일, 곧 시행 = 시행일 14일 안, new_in_force.py)에 맞는가.

    법령을 다시 가져와도 예전 기준으로 저장된 행은 지워지지 않는다(저장소에 지우기가 없고 DB는
    PM 담당). 그래서 읽을 때 거른다 (12-08: 지난 시행일 법령이 재안내 후보로 보이던 문제).
    식약처 공지는 게시일로 들어온 것이라 거르지 않는다.
    """
    run = local_db.get_run(run_id)
    if run is None:
        return lambda c: True
    start, end = date.fromisoformat(run.period_start[:10]), date.fromisoformat(run.period_end[:10])
    return lambda c: (
        is_notice(c)
        or new_in_force.is_new(c, start, end)
        or new_in_force.is_upcoming(c, start, end)
    )


def live_laws(run_id: int) -> list[LawChange]:
    """이 회차 법령 목록. 무관으로 뺀 공지, 나중에 법제처에 같은 이름이 생겨 겹친 공지,
    지금 기준에 맞지 않는 예전 행은 뺀다. 법령을 읽는 곳은 repo.list_law 대신 이것을 쓴다."""
    fits = _fits_rule(run_id)
    laws = [c for c in repo.list_law(run_id) if fits(c)]
    names = {c.law_name for c in laws if not is_notice(c) and c.law_name}
    return [c for c in laws if not dropped(c) and not (is_notice(c) and c.law_name in names)]


def in_law_section(raw: RawItem) -> bool:
    """이 원문 항목은 항목 카드가 아니라 법령 묶음에 보이는가 (무관이 아닌 식약처 공지)."""
    return raw.source == SOURCE and _label(raw.id) != Label.irrelevant
