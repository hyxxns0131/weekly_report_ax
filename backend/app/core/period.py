"""보고 기간·주차 계산 (C-01). 현황(KHS)·법령(LSH)·보고서(KHW)가 함께 쓴다.

규칙 (RULES.md 11-4, 12/7 KHW 결정 — 담당자는 금요일에 메일을 예약하고 월요일 8시에 도착한다):
- 이번 주는 날짜로 정한다. 월~금에 실행하면 그 주, 토·일에 실행하면 막 끝난 주.
- 보고 끝 = 그 주 금요일(마감·예약 발송하는 날). 수집 기간 = 토~금 (끝 - 6일 ~ 끝).
  금요일에 마감하니 월~일로 모으면 마감 뒤 토·일 자료가 영영 빠진다. 토~금이면 빈틈이 없다.
- 표기 기간(shown) = 그 주 월~금. 메일 부적합일자·화면 표기는 모두 이 값을 쓴다.
  화면은 따로 계산하지 않는다 (나중에 공휴일 규칙이 붙어도 여기 한 곳만 바꾼다).
  공휴일은 아직 빼지 않는다 (SAMC 확인 대기, 담당자가 고친다).
- 주차: 발송 월요일(= 끝 금요일 + 3일)이 그 달 몇 번째 월요일인지 센다.
  과거 메일 10통이 모두 이 규칙이다 (7/27~7/31 → 8/3 = 8월 1주차, 11/16~11/20 → 11/23 = 11월 4주차).
- 옛 실행(12/7 이전, 월~일로 저장)도 끝날의 금요일(friday_of)로 같은 주를 찾고 이름·표기를 계산한다.
"""

from datetime import date, timedelta

from pydantic import BaseModel

FRIDAY = 4


class ReportPeriod(BaseModel):
    period_start: date  # 수집 시작 (토)
    period_end: date  # 수집 끝 = 보고 끝 (금)
    week_label: str
    shown_start: date  # 표기 시작 (월)
    shown_end: date  # 표기 끝 (금)


def friday_of(d: date) -> date:
    """d와 같은 날이거나 그 앞의 가장 가까운 금요일. 저장된 보고 끝(금, 옛 실행은 일)에 쓴다."""
    return d - timedelta(days=(d.weekday() - FRIDAY) % 7)


def send_monday(period_end: date) -> date:
    """메일이 도착하는 날: 보고 끝 금요일 다음 월요일."""
    return friday_of(period_end) + timedelta(days=3)


def week_label(period_end: date) -> str:
    """'2026년 11월 4주차': 발송 월요일이 그 달 몇 번째 월요일인지."""
    monday = send_monday(period_end)
    return f"{monday.year}년 {monday.month}월 {(monday.day - 1) // 7 + 1}주차"


def shown_period(period_end: date) -> tuple[date, date]:
    """표기 기간 (월, 금). 메일 부적합일자 '11/16~11/20'과 화면 표기가 함께 쓴다."""
    friday = friday_of(period_end)
    return friday - timedelta(days=FRIDAY), friday


def report_period(reference: date) -> ReportPeriod:
    """기준일이 든 주. 월~금은 그 주 금요일, 토·일은 막 지난 금요일이 끝이다."""
    end = reference + timedelta(days=FRIDAY - reference.weekday())
    if reference.weekday() > FRIDAY:
        end = friday_of(reference)
    shown_start, shown_end = shown_period(end)
    return ReportPeriod(
        period_start=end - timedelta(days=6),
        period_end=end,
        week_label=week_label(end),
        shown_start=shown_start,
        shown_end=shown_end,
    )
