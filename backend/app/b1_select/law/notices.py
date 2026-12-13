"""B1-05·B1-14 식약처 공지 ↔ 법령 대조.

12-09 사용자 결정(해원님 제안): 식약처 공지(source mfds_notice: 정보마루 제개정고시 + 식약처 공고)는
📜 법령 묶음에 넣지 않고 부적합·검사지시처럼 원문 항목 카드(관련 / 검토 필요 / 무관)로 보인다.
공지 게시판은 정기 현황·명단·조사 알림이 대부분이라 법령으로 다루면 안 된다.
(12-08에는 공지를 법령 묶음으로 보였다.)
- 법령 묶음에는 법제처(법령·고시)만 둔다. 같은 법령명의 공지가 이번 주에 있으면 법제처 항목에
  "식약처 공지에도 있음"(crosscheck match)만 단다 (B1-14).
- 12-08에 법령 묶음으로 저장된 공지 행은 저장소에 지우기가 없어 읽을 때 뺀다(live_laws).
"""

import re
from collections.abc import Callable
from datetime import date

from app.b1_select.law import new_in_force
from app.core.schema import Crosscheck, LawChange, RawItem, Source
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


def raw_notices(run_id: int) -> list[RawItem]:
    return [r for r in repo.list_raw(run_id) if r.source == SOURCE]


def merge(laws: list[LawChange], notices: list[RawItem]) -> list[LawChange]:
    """법제처 등에서 고른 법령에 공지 대조 표시만 단다 (B1-14).
    공지 자체는 법령으로 넣지 않는다 (12-09, 원문 항목 카드로 보인다)."""
    by_name = {c.law_name: c for c in laws if c.law_name}
    for raw in notices:
        same = by_name.get(law_name(raw.title))
        if same is not None:
            same.crosscheck = Crosscheck.match
            same.crosscheck_note = NOTE_BOTH
    return list(laws)


def _fits_rule(run_id: int) -> Callable[[LawChange], bool]:
    """지금 고르는 기준(이번 주 공포·고시, new_in_force.py)에 맞는가. 12-11: 곧 시행 없앰.

    법령을 다시 가져와도 예전 기준으로 저장된 행은 지워지지 않는다(저장소에 지우기가 없고 DB는
    PM 담당). 그래서 읽을 때 거른다 (12-08: 지난 시행일 법령이 재안내 후보로 보이던 문제).
    """
    run = local_db.get_run(run_id)
    if run is None:
        return lambda c: True
    start, end = date.fromisoformat(run.period_start[:10]), date.fromisoformat(run.period_end[:10])
    # 지난 마감일 법령 중 지난주에 이미 받은 것은 이번 주가 아니다
    # (받을 때 규칙 only_after_deadline과 같게, 12-12 KHW).
    # 예전에 저장된 줄이 남아 화면엔 없는데 '법령 1건 고객사 확인 전'으로 막던 것.
    deadline = new_in_force.last_deadline(start)
    known = known_last_week(run_id, start)

    def fits(c: LawChange) -> bool:
        if (c.promulgated_at or c.effective_at) == deadline and c.id in known:
            return False
        return new_in_force.is_new(c, start, end)

    return fits


def known_last_week(run_id: int, start: date) -> set[str]:
    """지난주(마감일 = 이번 수집 시작 전날이 든 주) 회차에 이미 저장된 법령 id.

    같은 주는 금요일로 찾는다(run_for_week): 지난주가 예전 규칙(월~일)으로 저장돼 끝날이
    마감일과 달라도 찾는다 (12-12 KHW).
    """
    last = local_db.run_for_week(new_in_force.last_deadline(start))
    if last is None or last.id == run_id:
        return set()
    return {c.id for c in repo.list_law(last.id)}


def live_laws(run_id: int) -> list[LawChange]:
    """이 회차 법령 목록. 12-08에 저장된 공지 행과 지금 기준에 맞지 않는 예전 행은 뺀다.
    법령을 읽는 곳은 repo.list_law 대신 이것을 쓴다."""
    fits = _fits_rule(run_id)
    return [c for c in repo.list_law(run_id) if not is_notice(c) and fits(c)]
