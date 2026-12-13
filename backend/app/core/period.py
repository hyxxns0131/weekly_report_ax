"""보고 기간·주차 계산 (C-01). 현황(KHS)·법령(LSH)·보고서(KHW)가 함께 쓴다.

규칙 (RULES.md 11-4. 12/7 KHW 결정 + 12/10 SAMC 답 "마감 = 그 주 마지막 평일"):
- 이번 주는 날짜로 정한다. 월~금에 실행하면 그 주, 토·일에 실행하면 막 끝난 주.
- 보고 끝(마감) = 그 주 마지막 평일. 보통 금요일, 금요일이 공휴일이면 목요일(12/25 → 12/24).
  공휴일은 core/holidays.py (특일 API 하루 한 번 + 담당자가 직접 넣은 날). 둘 다 없으면 금요일.
- 수집 기간 = 지난 마감일 다음 날 ~ 이번 마감일. 빈틈·겹침이 없다.
  (b1 수집은 "수집 시작 전날 = 지난 마감일"부터 다시 받아 17시 뒤 글을 다음 주에 넣는다, LSH 12/10)
- 표기 기간(shown) = 그 주 첫 평일 ~ 마감일. 메일 부적합일자·화면 표기는 모두 이 값을 쓴다.
  화면은 따로 계산하지 않는다. 월요일 공휴일도 뺀다(과거 메일 2·6번, 12/10 KHW).
- 주차: 발송 월요일(= 그 주 금요일 + 3일)이 그 달 몇 번째 월요일인지 센다. 마감이 목요일이어도 같다.
  과거 메일 10통이 모두 이 규칙이다 (7/27~7/31 → 8/3 = 8월 1주차, 11/16~11/20 → 11/23 = 11월 4주차).
- 담당자가 그 주 마감일을 직접 고르면(12-11 LSH, core/holidays.manual_deadlines) 그 날이 마감일이다.
  수집 기간·부적합일자·다음 주 수집 시작이 모두 이 값을 따른다. 주차 이름은 그대로(금요일 기준).
- 같은 주 찾기는 "그 주의 금요일"(friday_of)로 한다. 저장된 보고 끝이
  금(보통)·목(공휴일)·일(12/7 이전 옛 실행) 어느 것이어도 같은 주로 묶인다.
"""

from datetime import date, timedelta

from pydantic import BaseModel

from app.core import holidays

FRIDAY = 4


class ReportPeriod(BaseModel):
    period_start: date  # 수집 시작 (지난 마감일 다음 날)
    period_end: date  # 수집 끝 = 보고 끝 = 마감일 (그 주 마지막 평일)
    week_label: str
    shown_start: date  # 표기 시작 (첫 평일, 보통 월)
    shown_end: date  # 표기 끝 (마감일)


def friday_of(d: date) -> date:
    """d가 든 주(월~일)의 금요일. 월~목은 뒤로, 토·일은 앞으로 찾는다.

    저장된 보고 끝(금, 공휴일 주는 목, 12/7 이전 옛 실행은 일)으로 같은 주를 찾을 때 쓴다.
    """
    return d + timedelta(days=FRIDAY - d.weekday())


def deadline(d: date) -> date:
    """d가 든 주의 마감일. 담당자가 직접 고른 날이 있으면 그 날, 없으면 마지막 평일."""
    picked = holidays.manual_deadlines().get(friday_of(d))
    return picked if picked is not None else default_deadline(d)


def default_deadline(d: date) -> date:
    """d가 든 주의 자동 마감일 = 마지막 평일 (금요일부터 거꾸로 공휴일이 아닌 첫날).

    월~금이 모두 공휴일이면(없겠지만) 금요일로 둔다.
    """
    friday = friday_of(d)
    for back in range(FRIDAY + 1):
        day = friday - timedelta(days=back)
        if not holidays.is_holiday(day):
            return day
    return friday


def send_monday(period_end: date) -> date:
    """메일이 도착하는 날: 그 주 금요일 다음 월요일."""
    return friday_of(period_end) + timedelta(days=3)


def week_label(period_end: date) -> str:
    """'2026년 11월 4주차': 발송 월요일이 그 달 몇 번째 월요일인지."""
    monday = send_monday(period_end)
    return f"{monday.year}년 {monday.month}월 {(monday.day - 1) // 7 + 1}주차"


def first_weekday(d: date) -> date:
    """d가 든 주의 첫 평일 (월요일부터 공휴일이 아닌 첫날). 모두 공휴일이면 월요일."""
    monday = friday_of(d) - timedelta(days=FRIDAY)
    for ahead in range(FRIDAY + 1):
        day = monday + timedelta(days=ahead)
        if not holidays.is_holiday(day):
            return day
    return monday


def shown_period(period_end: date) -> tuple[date, date]:
    """표기 기간 (첫 평일, 마감일). 메일 부적합일자 '11/16~11/20'과 화면 표기가 함께 쓴다.

    과거 메일처럼 앞뒤 공휴일을 뺀다 (12/10 KHW: 2번 8/18~8/21은 8/17 월 대체공휴일,
    6번 10/6~10/8은 10/5 월 대체공휴일 + 10/9 금 한글날). 옛 실행(일요일 저장)도 다시 계산한다.
    """
    friday = friday_of(period_end)
    return first_weekday(friday), deadline(friday)


def report_period(reference: date) -> ReportPeriod:
    """기준일이 든 주. 월~금은 그 주, 토·일은 막 끝난 주. 끝 = 그 주 마감일."""
    friday = friday_of(reference)  # 토·일이면 막 지난 금요일
    end = deadline(friday)
    start = deadline(friday - timedelta(days=7)) + timedelta(days=1)
    shown_start, shown_end = shown_period(end)
    return ReportPeriod(
        period_start=start,
        period_end=end,
        week_label=week_label(end),
        shown_start=shown_start,
        shown_end=shown_end,
    )
