"""B1-12 이번 주 법령 고르기 (12-08 기업 미팅: 공포·고시일 기준).

- 이번 주 법령(새 안내): 공포·고시(발령)일이 보고 기간(토~금) 안인 것만.
  기업 순서 ① "최근 일주일간 공지된 법령".
  공포일이 없는 자료(드라이브 문서 등)는 시행일로 보고, 둘 다 없으면 이번 주로 본다(놓치지 않게).
- 12-11 사용자 결정: "곧 시행"(시행일이 기간 끝 + 14일 안인 지난 개정)은 없앴다.
  시행일이 가까운 지난 법령은 이 단계에서 고르지 않는다. 재안내는 메일 탭·보고서 자동 생성의
  재안내 후보(law/announced.py: 예전에 안내함 + 시행일이 마감일 앞뒤 6개월 안)로만 한다.
- 12-11: 지난 마감일(수집 기간 시작 전날)도 받는다. 출처 수집과 같은 규칙(12-10 SAMC,
  collect/service.fetch_window): 지난주에 이미 받은 법령은 law/service.py가 빼고,
  남은 것은 마감 뒤에 들어온 법령이라 이번 주로 본다.
"""

from datetime import date, timedelta

from app.core.schema import LawChange


def last_deadline(period_start: date) -> date:
    """지난 마감일 = 수집 기간 시작 전날."""
    return period_start - timedelta(days=1)


def window(period_start: date, period_end: date) -> tuple[date, date]:
    """이번 회차가 보는 날짜 범위: 지난 마감일 ~ 이번 마감일 (출처 수집과 같음)."""
    return last_deadline(period_start), period_end


def is_new_dates(prom: date | None, eff: date | None, start: date, end: date) -> bool:
    """start·end는 보고 기간(토~금). 지난 마감일(start 전날)도 포함한다."""
    d = prom or eff
    return d is None or last_deadline(start) <= d <= end


def is_new(c: LawChange, start: date, end: date) -> bool:
    return is_new_dates(c.promulgated_at, c.effective_at, start, end)


def keep_dates(prom: date | None, eff: date | None, start: date, end: date) -> bool:
    """검색 행을 볼지 (공포일·시행일만으로).
    둘 다 없는 행은 이름으로 넓게 받은 검색이라 보지 않는다."""
    if prom is None and eff is None:
        return False
    return is_new_dates(prom, eff, start, end)


def pick(changes: list[LawChange], start: date, end: date) -> list[LawChange]:
    """이번 주 법령만. 날짜가 하나도 없는 자료는 고르지 않는다(드라이브 문서 등, 예전과 같음)."""
    return [c for c in changes if keep_dates(c.promulgated_at, c.effective_at, start, end)]
