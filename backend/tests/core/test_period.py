from datetime import date

import pytest

from app.core import period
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


# ── 마감 = 그 주 마지막 평일 (SAMC 12/10, LSH 요청) ──


def _holidays(monkeypatch: pytest.MonkeyPatch, *days: date) -> None:
    from app.core import holidays

    monkeypatch.setattr(
        holidays, "fetch_year", lambda year: {d: "공휴일" for d in days if d.year == year}
    )
    monkeypatch.setattr(holidays, "_write_cache", lambda year, d: None)


def test_friday_holiday_moves_deadline_to_thursday(monkeypatch: pytest.MonkeyPatch) -> None:
    """12/25(금)·1/1(금) 두 주 연속: 마감 12/24(목)·12/31(목), 수집은 지난 마감 다음 날부터."""
    _holidays(monkeypatch, date(2026, 12, 25), date(2027, 1, 1))
    xmas = period.report_period(date(2026, 12, 22))
    assert (xmas.period_start, xmas.period_end) == (date(2026, 12, 19), date(2026, 12, 24))
    assert (xmas.shown_start, xmas.shown_end) == (date(2026, 12, 21), date(2026, 12, 24))
    assert xmas.week_label == "2026년 12월 4주차"  # 발송 월요일 12/28
    newyear = period.report_period(date(2026, 12, 31))
    assert (newyear.period_start, newyear.period_end) == (date(2026, 12, 25), date(2026, 12, 31))
    assert newyear.week_label == "2027년 1월 1주차"  # 발송 월요일 1/4
    after = period.report_period(date(2027, 1, 6))
    assert (after.period_start, after.period_end) == (date(2027, 1, 1), date(2027, 1, 8))
    # 공휴일인 금요일(12/25)에 열어도 그 주, 토요일(12/26)도 막 끝난 그 주
    assert period.report_period(date(2026, 12, 25)).period_end == date(2026, 12, 24)
    assert period.report_period(date(2026, 12, 26)).period_end == date(2026, 12, 24)


def test_same_week_with_thursday_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """같은 주 찾기: 목(공휴일 주)·금·일(옛 실행) 끝이 모두 같은 금요일로 묶인다."""
    _holidays(monkeypatch, date(2026, 12, 25))
    friday = date(2026, 12, 25)
    assert {period.friday_of(date(2026, 12, d)) for d in (21, 24, 25, 27)} == {friday}
    assert period.shown_period(date(2026, 12, 27)) == (date(2026, 12, 21), date(2026, 12, 24))


def test_no_holiday_data_keeps_friday() -> None:
    """API를 못 부르면(conftest 기본) 금요일 마감 그대로."""
    p = period.report_period(date(2026, 12, 22))
    assert (p.period_start, p.period_end) == (date(2026, 12, 19), date(2026, 12, 25))


def test_holiday_items_one_or_many() -> None:
    """특일 API 응답: 한 건이면 dict, 여러 건이면 list, 없으면 빈 문자열. 쉬는 날만."""
    from app.core import holidays

    one = {"response": {"body": {"items": {"item": {"locdate": 20261225, "isHoliday": "Y"}}}}}
    many = {
        "response": {
            "body": {
                "items": {
                    "item": [
                        {"locdate": 20260101, "isHoliday": "Y"},
                        {"locdate": 20260102, "isHoliday": "N"},
                    ]
                }
            }
        }
    }
    none = {"response": {"body": {"items": ""}}}
    assert [holidays._day(i) for i in holidays._items(one)] == [date(2026, 12, 25)]
    assert [holidays._day(i) for i in holidays._items(many)] == [date(2026, 1, 1), None]
    assert holidays._items(none) == []


def test_holiday_cache_only_when_found(monkeypatch: pytest.MonkeyPatch) -> None:
    """받은 해만 캐시, 0건(자료 아직 없음)·실패는 캐시하지 않는다 (캐시는 conftest의 임시 폴더)."""
    from app.core import holidays

    found = {date(2026, 12, 25): "기독탄신일"}
    monkeypatch.setattr(holidays, "fetch_year", lambda year: found if year == 2026 else {})
    assert holidays.is_holiday(date(2026, 12, 25))
    assert not holidays.is_holiday(date(2027, 1, 1))
    cache = holidays._cache_path().read_text(encoding="utf-8")
    assert '"2026"' in cache and '"2027"' not in cache
    holidays._memory.clear()  # 다음 실행: API 없이 캐시에서 읽는다
    monkeypatch.setattr(holidays, "fetch_year", lambda year: None)
    assert holidays.is_holiday(date(2026, 12, 25))


# ── 12/10 KHW: 부적합일자 첫 평일, 공휴일 이름·상태·직접 넣기·하루 한 번 다시 받기 ──


def test_past_mail_weeks_skip_monday_and_friday_holidays(monkeypatch: pytest.MonkeyPatch) -> None:
    """과거 메일 2번 8/18~8/21(8/17 월 대체공휴일), 6번 10/6~10/8(10/5 월 + 10/9 금)."""
    _holidays(monkeypatch, date(2026, 8, 17), date(2026, 10, 5), date(2026, 10, 9))
    two = period.report_period(date(2026, 8, 19))
    assert (two.shown_start, two.shown_end) == (date(2026, 8, 18), date(2026, 8, 21))
    six = period.report_period(date(2026, 10, 7))
    assert (six.shown_start, six.shown_end) == (date(2026, 10, 6), date(2026, 10, 8))
    assert six.week_label == "2026년 10월 2주차"  # 주차는 그대로 (발송 월요일 10/12)
    # 수집 기간은 월요일 공휴일과 상관없이 지난 마감 다음 날부터 (빠지는 자료 없음)
    assert six.period_start == date(2026, 10, 3)


def test_calendar_status_ok_failed_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import holidays

    assert holidays.status(2026) == "failed"  # conftest: API 못 부름
    holidays._memory.clear()
    monkeypatch.setattr(holidays, "fetch_year", lambda year: {} if year == 2027 else None)
    assert holidays.status(2027) == "empty"  # 응답은 왔는데 0건 = 아직 안 올라온 해
    _holidays(monkeypatch, date(2026, 12, 25))
    holidays._memory.clear()
    assert holidays.status(2026) == "ok"
    assert holidays.names(2026)[date(2026, 12, 25)] == ("공휴일", False)


def test_calendar_refetched_once_a_day(monkeypatch: pytest.MonkeyPatch) -> None:
    """임시공휴일이 늦게 정해질 수 있어 하루에 한 번 다시 받는다. 실패하면 전에 받은 목록."""
    from app.core import holidays

    calls: list[int] = []
    today = [date(2026, 12, 10)]
    monkeypatch.setattr(holidays, "_today", lambda: today[0])

    def first(year: int) -> dict[date, str]:
        calls.append(year)
        return {date(2026, 12, 25): "기독탄신일"}

    monkeypatch.setattr(holidays, "fetch_year", first)
    assert holidays.is_holiday(date(2026, 12, 25)) and holidays.is_holiday(date(2026, 12, 25))
    assert calls == [2026]  # 같은 날은 한 번만

    def later(year: int) -> dict[date, str]:
        calls.append(year)
        return {date(2026, 12, 25): "기독탄신일", date(2026, 12, 24): "임시공휴일"}

    today[0] = date(2026, 12, 11)
    monkeypatch.setattr(holidays, "fetch_year", later)
    assert holidays.is_holiday(date(2026, 12, 24))  # 다음 날 다시 받아 임시공휴일 반영
    today[0] = date(2026, 12, 12)
    monkeypatch.setattr(holidays, "fetch_year", lambda year: None)  # 다시 받기 실패
    assert holidays.status(2026) == "ok" and holidays.is_holiday(date(2026, 12, 24))


def test_manual_holiday_moves_deadline_and_shown_start() -> None:
    """달력을 못 받아도 직접 넣은 날로 마감일·부적합일자가 바뀐다. 지우면 돌아온다."""
    from app.core import holidays

    holidays.add_manual(date(2026, 12, 25), "성탄절")
    holidays.add_manual(date(2026, 12, 21), "")
    p = period.report_period(date(2026, 12, 22))
    assert (p.shown_start, p.shown_end, p.period_end) == (
        date(2026, 12, 22),
        date(2026, 12, 24),
        date(2026, 12, 24),
    )
    assert holidays.names(2026)[date(2026, 12, 21)] == ("공휴일", True)
    assert holidays.remove_manual(date(2026, 12, 25)) is True
    assert holidays.remove_manual(date(2026, 12, 25)) is False
    assert period.report_period(date(2026, 12, 22)).period_end == date(2026, 12, 25)
