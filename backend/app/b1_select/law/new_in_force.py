"""B1-12 이번 주 법령 고르기 (12-08 기업 미팅: 공포·고시일 기준).

- 새 안내(이번 주 법령): 공포·고시(발령)일이 보고 기간(토~금) 안.
  기업 순서 ① "최근 일주일간 공지된 법령".
  공포일이 없는 자료(드라이브 문서 등)는 시행일로 보고, 둘 다 없으면 이번 주로 본다(놓치지 않게).
- 곧 시행(재안내 후보): 시행일이 보고 기간 시작일 ~ 기간 끝 + UPCOMING_DAYS 안.
  기업 순서 ② "곧 시행되는 법령".
  메일이 주 1회라 7일로 잡으면 한 번도 안 걸릴 수 있어 14일로 둔다(시행 전 두 번 안내 기회).
- 새 안내이면서 곧 시행이면 새 안내로 본다.
- 공포와 시행이 1~2년 떨어진 개정은 법제처 검색 범위를 벗어날 수 있어, 한 번 본 법령을
  law/watch.py에 기록해 두고 시행일이 다가오면 그 기록에서도 꺼낸다.
"""

from datetime import date, timedelta

from app.core.schema import LawChange

UPCOMING_DAYS = 14


def upcoming_end(period_end: date) -> date:
    return period_end + timedelta(days=UPCOMING_DAYS)


def window(period_start: date, period_end: date) -> tuple[date, date]:
    """이번 회차가 보는 날짜 범위 전체 (화면 안내용): 기간 시작 ~ 곧 시행 끝."""
    return period_start, upcoming_end(period_end)


def is_new_dates(prom: date | None, eff: date | None, start: date, end: date) -> bool:
    d = prom or eff
    return d is None or start <= d <= end


def is_upcoming_dates(eff: date | None, start: date, end: date) -> bool:
    return eff is not None and start <= eff <= upcoming_end(end)


def is_new(c: LawChange, start: date, end: date) -> bool:
    return is_new_dates(c.promulgated_at, c.effective_at, start, end)


def is_upcoming(c: LawChange, start: date, end: date) -> bool:
    return not is_new(c, start, end) and is_upcoming_dates(c.effective_at, start, end)


def keep_dates(prom: date | None, eff: date | None, start: date, end: date) -> bool:
    """검색 행을 볼지 (공포일·시행일만으로).
    둘 다 없는 행은 이름으로 넓게 받은 검색이라 보지 않는다."""
    if prom is None and eff is None:
        return False
    return is_new_dates(prom, eff, start, end) or is_upcoming_dates(eff, start, end)


def pick(changes: list[LawChange], start: date, end: date) -> list[LawChange]:
    """새 안내 + 곧 시행. 날짜가 하나도 없는 자료는 고르지 않는다(드라이브 문서 등, 예전과 같음)."""
    return [c for c in changes if keep_dates(c.promulgated_at, c.effective_at, start, end)]
