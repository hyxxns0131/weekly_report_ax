from datetime import date

import pytest

from app.core.period import report_period, unfit_end, week_label


@pytest.mark.parametrize(
    ("reference", "start", "end"),
    [
        (date(2026, 11, 25), date(2026, 11, 16), date(2026, 11, 22)),  # 수요일 → 지난주
        (date(2026, 11, 23), date(2026, 11, 16), date(2026, 11, 22)),  # 월요일 → 지난주
        (date(2026, 11, 27), date(2026, 11, 23), date(2026, 11, 29)),  # 금요일 → 이번 주
        (date(2026, 11, 29), date(2026, 11, 23), date(2026, 11, 29)),  # 일요일 → 이번 주
    ],
)
def test_report_period(reference: date, start: date, end: date) -> None:
    p = report_period(reference)
    assert (p.period_start, p.period_end) == (start, end)


@pytest.mark.parametrize(
    ("start", "label"),
    [
        # 과거 메일 10통의 실제 제목 (보고 기간 월요일 → 주차)
        (date(2026, 7, 27), "2026년 8월 1주차"),  # 메일 1: 7/27~7/31 → 8/3
        (date(2026, 8, 17), "2026년 8월 4주차"),  # 메일 2
        (date(2026, 8, 24), "2026년 8월 5주차"),  # 메일 3: 8/24~8/28 → 8/31
        (date(2026, 9, 7), "2026년 9월 2주차"),  # 메일 4
        (date(2026, 9, 14), "2026년 9월 3주차"),  # 메일 5
        (date(2026, 10, 5), "2026년 10월 2주차"),  # 메일 6
        (date(2026, 10, 19), "2026년 10월 4주차"),  # 메일 7
        (date(2026, 10, 26), "2026년 11월 1주차"),  # 메일 8: 10/26~10/30 → 11/2
        (date(2026, 11, 9), "2026년 11월 3주차"),  # 메일 9
        (date(2026, 11, 16), "2026년 11월 4주차"),  # 메일 10: 11/16~11/20 → 11/23
    ],
)
def test_week_label_is_nth_monday_of_send_day(start: date, label: str) -> None:
    assert week_label(start) == label


def test_report_period_label_and_unfit_days() -> None:
    p = report_period(date(2026, 11, 25))
    assert p.week_label == "2026년 11월 4주차"
    assert unfit_end(p.period_start) == date(2026, 11, 20)  # 부적합일자는 월~금
    assert report_period(date(2026, 12, 5)).week_label == "2026년 12월 1주차"  # 11/30 주 → 12/7
