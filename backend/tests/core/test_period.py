from datetime import date

import pytest

from app.core.period import friday_of, report_period, shown_period, week_label


@pytest.mark.parametrize(
    "reference",
    # 12/7 결정 문서: 월~금은 그 주, 토·일은 막 끝난 주
    [
        date(2026, 12, 7),
        date(2026, 12, 9),
        date(2026, 12, 11),
        date(2026, 12, 12),
        date(2026, 12, 13),
    ],
)
def test_report_period_is_sat_to_fri(reference: date) -> None:
    p = report_period(reference)
    assert (p.period_start, p.period_end) == (date(2026, 12, 5), date(2026, 12, 11))  # 수집 토~금
    assert (p.shown_start, p.shown_end) == (date(2026, 12, 7), date(2026, 12, 11))  # 표기 월~금
    assert p.week_label == "2026년 12월 2주차"


def test_report_period_past_mail_week() -> None:
    p = report_period(date(2026, 11, 20))  # 금요일
    assert (p.period_start, p.period_end) == (date(2026, 11, 14), date(2026, 11, 20))
    assert (p.shown_start, p.shown_end) == (date(2026, 11, 16), date(2026, 11, 20))
    assert p.week_label == "2026년 11월 4주차"
    assert report_period(date(2026, 11, 25)).week_label == "2026년 11월 5주차"  # 11/23 주 → 11/30


@pytest.mark.parametrize(
    ("friday", "label"),
    [
        # 과거 메일 10통의 실제 제목 (보고 끝 금요일 → 발송 월요일 → 주차)
        (date(2026, 7, 31), "2026년 8월 1주차"),  # 메일 1: 7/27~7/31 → 8/3
        (date(2026, 8, 21), "2026년 8월 4주차"),  # 메일 2
        (date(2026, 8, 28), "2026년 8월 5주차"),  # 메일 3: 8/24~8/28 → 8/31
        (date(2026, 9, 11), "2026년 9월 2주차"),  # 메일 4
        (date(2026, 9, 18), "2026년 9월 3주차"),  # 메일 5
        (date(2026, 10, 9), "2026년 10월 2주차"),  # 메일 6
        (date(2026, 10, 23), "2026년 10월 4주차"),  # 메일 7
        (date(2026, 10, 30), "2026년 11월 1주차"),  # 메일 8: 10/26~10/30 → 11/2
        (date(2026, 11, 13), "2026년 11월 3주차"),  # 메일 9
        (date(2026, 11, 20), "2026년 11월 4주차"),  # 메일 10: 11/16~11/20 → 11/23
    ],
)
def test_week_label_is_nth_monday_of_send_day(friday: date, label: str) -> None:
    assert week_label(friday) == label
    assert report_period(friday).week_label == label


def test_old_mon_to_sun_run_keeps_its_week() -> None:
    """12/7 이전 실행은 월~일로 저장돼 있다. 끝(일)의 금요일로 같은 주를 계산한다."""
    old_end = date(2026, 12, 13)  # 옛 12/7~12/13
    assert friday_of(old_end) == date(2026, 12, 11)
    assert week_label(old_end) == "2026년 12월 2주차"
    assert shown_period(old_end) == (date(2026, 12, 7), date(2026, 12, 11))
    assert week_label(date(2026, 11, 22)) == "2026년 11월 4주차"  # 옛 11/16~11/22
