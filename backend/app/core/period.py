"""보고 기간·주차 계산 (C-01). 현황(KHS)·법령(LSH)·보고서(KHW)가 함께 쓴다.

규칙 (RULES.md 11-4, 기존 도구 build_weekly 이어받음):
- 금·토·일에 실행하면 이번 주(월~일), 월~목에 실행하면 지난주(월~일). 수집 기간은 월~일 그대로다.
- 주차: 보고 기간 다음 월요일(메일 보내는 날)이 그 달 몇 번째 월요일인지 센다.
  과거 메일 10통이 모두 이 규칙이다 (7/27~7/31 → 8/3 = 8월 1주차, 11/16~11/20 → 11/23 = 11월 4주차).
  12/3 KHW 확정, 12/5 반영 (docs/b2/discussion_week_label.md).
- 부적합일자(메일 부적합 섹션 제목 괄호): 보고 기간의 월~금 (과거 메일 10통, 12/5 KHW).
  공휴일은 빼지 않는다 (과거 메일은 공휴일을 뺀 주가 있음 → 담당자가 고친다).
"""

from datetime import date, timedelta

from pydantic import BaseModel

FRIDAY = 4


class ReportPeriod(BaseModel):
    period_start: date
    period_end: date
    week_label: str


def send_monday(period_start: date) -> date:
    """메일 보내는 날: 보고 기간(월~일) 다음 월요일."""
    return period_start + timedelta(days=7)


def week_label(period_start: date) -> str:
    """'2026년 11월 4주차': 보내는 월요일이 그 달 몇 번째 월요일인지."""
    monday = send_monday(period_start)
    return f"{monday.year}년 {monday.month}월 {(monday.day - 1) // 7 + 1}주차"


def unfit_end(period_start: date) -> date:
    """부적합일자 끝 = 보고 기간의 금요일 (과거 메일 '부적합일자 : 11/16~11/20')."""
    return period_start + timedelta(days=FRIDAY)


def report_period(reference: date) -> ReportPeriod:
    monday_this_week = reference - timedelta(days=reference.weekday())
    start = (
        monday_this_week if reference.weekday() >= FRIDAY else monday_this_week - timedelta(days=7)
    )
    end = start + timedelta(days=6)
    return ReportPeriod(period_start=start, period_end=end, week_label=week_label(start))
