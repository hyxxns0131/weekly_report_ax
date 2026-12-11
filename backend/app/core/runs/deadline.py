"""그 주 마감일과 공휴일 (C-06, 12/10 KHW). 이번 주 현황 마감 칸이 쓴다.

- 마감일 = 그 주 마지막 평일, 부적합일자 = 첫 평일 ~ 마감일 (core/period.py).
- 공휴일 달력을 못 받았거나(연결 실패) 그해 자료가 아직 없으면 그 사실을 알려,
  담당자가 공휴일을 직접 넣게 한다. 넣거나 지우면 마감 전 주의 수집 기간을 다시 계산한다.
- 12-11 LSH: 담당자가 그 주 마감일을 직접 고를 수 있다(그 주 월~금, 공휴일 아님, 마감 전 주만).
  고르거나 되돌리면 수집 기간·부적합일자·다음 주 수집 시작을 바로 다시 계산한다.
"""

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel

from app.core import holidays
from app.core.period import FRIDAY, default_deadline, friday_of, shown_period
from app.core.storage import local_db

CalendarState = Literal["ok", "failed", "empty"]


class Holiday(BaseModel):
    date: date
    name: str
    manual: bool  # 담당자가 직접 넣은 날


class Deadline(BaseModel):
    run_id: int
    shown_start: date  # 부적합일자 시작 (첫 평일)
    shown_end: date  # 마감일 (마지막 평일)
    calendar: CalendarState  # 이 주 공휴일 달력 상태
    calendar_year: int  # calendar가 failed·empty일 때 그 해
    week_holidays: list[Holiday]  # 이 주(월~금) 공휴일
    manual_days: list[Holiday]  # 직접 넣은 공휴일 전체 (지우기 목록)
    default_end: date  # 자동 마감일 (공휴일로 계산한 마지막 평일)
    picked: bool  # 담당자가 마감일을 직접 골랐는지
    closed: bool  # 마감한 주 (마감일을 바꿀 수 없음)


class PickError(ValueError):
    """마감일을 고를 수 없음. status는 HTTP 코드."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _weekdays(friday: date) -> list[date]:
    return [friday - timedelta(days=FRIDAY - i) for i in range(FRIDAY + 1)]


def _calendar(days: list[date]) -> tuple[CalendarState, int]:
    """이 주에 걸친 해의 달력 상태. 하나라도 연결 실패면 failed, 아니면 자료 없음이면 empty."""
    states = {d.year: holidays.status(d.year) for d in days}
    for want in ("failed", "empty"):
        for year, st in sorted(states.items()):
            if st == want:
                return want, year
    return "ok", days[-1].year


def manual_days() -> list[Holiday]:
    return [Holiday(date=d, name=n, manual=True) for d, n in sorted(holidays.manual().items())]


def of_run(run: local_db.RunRow) -> Deadline:
    # 달력을 새로 받았으면 저장된 수집 기간도 맞춘다 (마감 전 주만, b1 수집이 읽는 값)
    local_db.refresh_open_periods()
    friday = friday_of(date.fromisoformat(run.period_end[:10]))
    days = _weekdays(friday)
    state, year = _calendar(days)
    week: list[Holiday] = []
    for d in days:
        found = holidays.names(d.year).get(d)
        if found:
            week.append(Holiday(date=d, name=found[0], manual=found[1]))
    start, end = shown_period(friday)
    return Deadline(
        run_id=run.id,
        shown_start=start,
        shown_end=end,
        calendar=state,
        calendar_year=year,
        week_holidays=week,
        manual_days=manual_days(),
        default_end=default_deadline(friday),
        picked=friday in holidays.manual_deadlines(),
        closed=bool(run.closed_at),
    )


def pick(run: local_db.RunRow, day: date | None) -> local_db.RunRow:
    """그 주 마감일을 직접 고른다(None이면 자동으로 되돌림). 바뀐 실행을 돌려준다.

    고를 수 있는 날: 그 주 월~금 중 공휴일이 아닌 날. 마감한 주는 보낸 기록이라 바꾸지 않는다.
    자동 마감일과 같은 날을 고르면 고른 기록을 지운다(자동과 같으니까).
    """
    if run.closed_at:
        raise PickError(409, "마감한 주는 마감일을 바꿀 수 없어요. 마감을 풀고 바꿔 주세요.")
    friday = friday_of(date.fromisoformat(run.period_end[:10]))
    if day is not None:
        if day.weekday() > FRIDAY or friday_of(day) != friday:
            raise PickError(400, "그 주 월~금 중에서 골라 주세요.")
        if holidays.is_holiday(day):
            raise PickError(400, "공휴일은 마감일로 고를 수 없어요.")
        if day == default_deadline(friday):
            day = None
    holidays.set_manual_deadline(friday, day)
    local_db.refresh_open_periods()
    return local_db.get_run(run.id) or run


def add(day: date, name: str) -> list[Holiday]:
    holidays.add_manual(day, name)
    local_db.refresh_open_periods()
    return manual_days()


def remove(day: date) -> bool:
    found = holidays.remove_manual(day)
    if found:
        local_db.refresh_open_periods()
    return found
