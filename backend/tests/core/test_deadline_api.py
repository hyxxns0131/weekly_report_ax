"""이번 주 현황 마감 칸: 마감일·공휴일 달력 상태·공휴일 직접 넣기 API (C-06, 12/10 KHW)."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

H = dict[str, str]


def _run(client: TestClient, h: H, ref: str) -> dict[str, Any]:
    res = client.post("/api/core/runs", json={"reference_date": ref}, headers=h)
    assert res.status_code == 200
    return res.json()


def test_deadline_says_calendar_failed(client: TestClient, auth_headers: H) -> None:
    run = _run(client, auth_headers, "2026-12-22")
    d = client.get(f"/api/core/runs/{run['id']}/deadline", headers=auth_headers).json()
    assert d["calendar"] == "failed" and d["calendar_year"] == 2026
    assert (d["shown_start"], d["shown_end"]) == ("2026-12-21", "2026-12-25")
    assert d["week_holidays"] == [] and d["manual_days"] == []


def test_add_holiday_updates_open_weeks_only(client: TestClient, auth_headers: H) -> None:
    """금요일을 넣으면 그 주 마감이 목요일로, 다음 주 수집 시작이 금요일로. 마감한 주는 그대로."""
    from app.core.storage import local_db

    xmas = _run(client, auth_headers, "2026-12-22")
    after = _run(client, auth_headers, "2026-12-29")
    closed = _run(client, auth_headers, "2026-12-08")
    local_db.close_run(closed["id"], "test")

    res = client.post(
        "/api/core/holidays", json={"date": "2026-12-25", "name": "성탄절"}, headers=auth_headers
    )
    assert res.status_code == 200
    assert res.json() == [{"date": "2026-12-25", "name": "성탄절", "manual": True}]
    x = local_db.get_run(xmas["id"])
    a = local_db.get_run(after["id"])
    assert x is not None and a is not None
    assert (x.period_end, x.shown_end) == ("2026-12-24", "2026-12-24")
    assert a.period_start == "2026-12-25"
    d = client.get(f"/api/core/runs/{xmas['id']}/deadline", headers=auth_headers).json()
    assert d["week_holidays"] == [{"date": "2026-12-25", "name": "성탄절", "manual": True}]

    # 마감한 주에 공휴일을 넣어도 저장된 수집 기간은 그대로
    client.post("/api/core/holidays", json={"date": "2026-12-11"}, headers=auth_headers)
    c = local_db.get_run(closed["id"])
    assert c is not None and c.period_end == "2026-12-11"

    res = client.delete("/api/core/holidays/2026-12-25", headers=auth_headers)
    assert res.status_code == 200
    x = local_db.get_run(xmas["id"])
    assert x is not None and x.period_end == "2026-12-25"


def test_weekend_and_unknown_day(client: TestClient, auth_headers: H) -> None:
    res = client.post("/api/core/holidays", json={"date": "2026-12-26"}, headers=auth_headers)
    assert res.status_code == 400 and "평일" in res.json()["detail"]
    assert client.delete("/api/core/holidays/2026-12-24", headers=auth_headers).status_code == 404


def test_holiday_api_needs_login(client: TestClient) -> None:
    assert client.post("/api/core/holidays", json={"date": "2026-12-24"}).status_code == 401


def test_late_calendar_fixes_open_week(
    client: TestClient, auth_headers: H, monkeypatch: pytest.MonkeyPatch
) -> None:
    """달력을 못 받은 채 만든 주(금요일 끝)도 나중에 달력을 받으면 수집 기간이 목요일로 맞춰진다."""
    from app.core import holidays
    from app.core.storage import local_db

    run = _run(client, auth_headers, "2026-12-22")
    assert run["period_end"] == "2026-12-25"  # conftest: 달력 못 받음 → 금요일
    holidays._memory.clear()
    monkeypatch.setattr(holidays, "fetch_year", lambda year: {date(2026, 12, 25): "기독탄신일"})
    monkeypatch.setattr(holidays, "_write_cache", lambda year, d: None)
    d = client.get(f"/api/core/runs/{run['id']}/deadline", headers=auth_headers).json()
    assert d["calendar"] == "ok" and d["shown_end"] == "2026-12-24"
    fixed = local_db.get_run(run["id"])
    assert fixed is not None and fixed.period_end == "2026-12-24"
