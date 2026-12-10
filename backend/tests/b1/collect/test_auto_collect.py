"""자동 수집·분석 (collect/auto.py, 12-10). 가상 자료·데모 출처만 쓴다."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.b1_select.collect import auto
from app.core import holidays
from app.core.storage import local_db

KST = ZoneInfo("Asia/Seoul")


def at(day: str, hour: int = 9) -> datetime:
    return datetime.fromisoformat(day).replace(hour=hour, tzinfo=KST)


@pytest.fixture
def db(client: TestClient) -> None:
    """client가 임시 DB·임시 data/로 서버를 띄운다 (tests/conftest.py, tests/b1/conftest.py)."""


def test_runs_monday_to_day_before_deadline(db: None) -> None:
    # 2026-12-07(월) ~ 12-11(금) 주: 월~목은 차례, 금(마감일)·토·일은 아님
    for day in ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"]:
        assert auto.check(at(day))[0], day
    due, reason, end = auto.check(at("2026-12-11"))
    assert not due and "직접" in reason and end == date(2026, 12, 11)
    assert not auto.check(at("2026-12-12"))[0]  # 토: 막 끝난 주
    assert not auto.check(at("2026-12-13"))[0]  # 일


def test_holiday_friday_moves_deadline_to_thursday(
    db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 12/25(금) 공휴일 → 마감 12/24(목): 월~수만 자동, 목·금은 아님
    def fake_year(year: int) -> dict[date, str]:  # #152: 날짜 → 공휴일 이름
        return {date(2026, 12, 25): "기독탄신일"} if year == 2026 else {}

    monkeypatch.setattr(holidays, "fetch_year", fake_year)
    monkeypatch.setattr(holidays, "_memory", {})
    assert auto.check(at("2026-12-23"))[0]
    due, _, end = auto.check(at("2026-12-24"))
    assert not due and end == date(2026, 12, 24)
    assert not auto.check(at("2026-12-25"))[0]


def test_once_a_day_and_closed_week(db: None) -> None:
    now = at("2026-12-08")
    s = auto.run_if_due(now)
    assert s.last.ok, s.last.message
    assert s.last.day == date(2026, 12, 8) and s.last.run_id is not None
    run = local_db.get_run(s.last.run_id)
    assert run is not None and run.period_end == "2026-12-11"
    # 같은 날 다시: 하지 않는다
    again = auto.run_if_due(now + timedelta(hours=3))
    assert not again.due_today and again.last.at == s.last.at
    # 다음 날은 다시 차례, 마감하면 아님
    assert auto.check(at("2026-12-09"))[0]
    local_db.close_run(s.last.run_id, "tester")
    due, reason, _ = auto.check(at("2026-12-09"))
    assert not due and "마감" in reason


def test_failure_retries_after_an_hour_max_three(db: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b1_select import pipeline

    def broken(run_id: int) -> None:
        raise RuntimeError("고객사 목록을 읽지 못했습니다")

    monkeypatch.setattr(pipeline, "analyze", broken)
    t = at("2026-12-08")
    s = auto.run_if_due(t)
    assert not s.last.ok and "고객사 목록" in s.last.message and s.last.tries == 1
    assert not auto.check(t + timedelta(minutes=30))[0]  # 1시간 전에는 다시 안 함
    assert auto.check(t + timedelta(hours=2))[0]
    auto.run_if_due(t + timedelta(hours=2))
    auto.run_if_due(t + timedelta(hours=4))
    due, reason, _ = auto.check(t + timedelta(hours=6))
    assert not due and "3번" in reason


def test_manual_collect_waits_while_auto_runs(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    run = local_db.open_current_run(date(2026, 12, 8), "tester")
    assert auto._lock.acquire(blocking=False)
    try:
        res = client.post(f"/api/b1/runs/{run.id}/analyze", headers=auth_headers)
        assert res.status_code == 409 and "자동 수집" in res.json()["detail"]
        res = client.get("/api/b1/collect/auto", headers=auth_headers)
        assert res.status_code == 200 and res.json()["running"] is True
    finally:
        auto._lock.release()


def test_switch_off(db: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(auto.ENV_SWITCH, "off")
    assert not auto.check(at("2026-12-08"))[0]
    assert auto.start() is None


def test_runs_from_nine_am(db: None) -> None:
    # 수집일이어도 9시 전에는 아님, 9시부터 차례
    due, reason, _ = auto.check(at("2026-12-08", hour=8))
    assert not due and "9시" in reason
    assert auto.check(at("2026-12-08", hour=9))[0]
    assert auto.check(at("2026-12-08", hour=15))[0]  # 9시에 꺼져 있었으면 그날 따라잡기


def test_next_wake_is_nine_or_retry(db: None, monkeypatch: pytest.MonkeyPatch) -> None:
    assert auto.next_wake(at("2026-12-08", hour=7)) == at("2026-12-08", hour=9)
    assert auto.next_wake(at("2026-12-08", hour=10)) == at("2026-12-09", hour=9)
    # 오늘 실패했으면 1시간 뒤 다시
    from app.b1_select import pipeline

    def broken(run_id: int) -> None:
        raise RuntimeError("고객사 목록을 읽지 못했습니다")

    monkeypatch.setattr(pipeline, "analyze", broken)
    t = at("2026-12-08")
    auto.run_if_due(t)
    assert auto.next_wake(t + timedelta(minutes=5)) == t + timedelta(hours=1)
