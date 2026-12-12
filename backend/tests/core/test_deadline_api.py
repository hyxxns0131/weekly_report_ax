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


def test_pick_deadline_moves_period_and_next_week(client: TestClient, auth_headers: H) -> None:
    """마감일을 고르면 그 주 수집 끝·부적합일자, 다음 주 수집 시작이 같이 바뀐다 (12-11 LSH)."""
    from app.core.storage import local_db

    week = _run(client, auth_headers, "2026-12-09")  # 12/7~12/11 주
    nxt = _run(client, auth_headers, "2026-12-16")
    url = f"/api/core/runs/{week['id']}/deadline"

    res = client.put(url, json={"date": "2026-12-10"}, headers=auth_headers)  # 목요일로
    assert res.status_code == 200, res.text
    d = res.json()
    assert (d["shown_end"], d["default_end"], d["picked"]) == ("2026-12-10", "2026-12-11", True)
    w, n = local_db.get_run(week["id"]), local_db.get_run(nxt["id"])
    assert w is not None and n is not None
    assert (w.period_end, w.shown_end, w.week_label) == (
        "2026-12-10",
        "2026-12-10",
        week["week_label"],
    )
    assert n.period_start == "2026-12-11"  # 금요일 글은 다음 주로

    # 자동으로 되돌리기
    d = client.put(url, json={"date": None}, headers=auth_headers).json()
    assert (d["shown_end"], d["picked"]) == ("2026-12-11", False)
    n = local_db.get_run(nxt["id"])
    assert n is not None and n.period_start == "2026-12-12"


def test_pick_deadline_rules(client: TestClient, auth_headers: H) -> None:
    from app.core.storage import local_db

    week = _run(client, auth_headers, "2026-12-09")
    url = f"/api/core/runs/{week['id']}/deadline"
    for day in ("2026-12-12", "2026-12-04"):  # 토요일, 다른 주
        res = client.put(url, json={"date": day}, headers=auth_headers)
        assert res.status_code == 400 and "월~금" in res.json()["detail"]
    client.post("/api/core/holidays", json={"date": "2026-12-09"}, headers=auth_headers)
    res = client.put(url, json={"date": "2026-12-09"}, headers=auth_headers)
    assert res.status_code == 400 and "공휴일" in res.json()["detail"]
    # 자동 마감일과 같은 날을 고르면 고른 기록이 남지 않는다
    d = client.put(url, json={"date": "2026-12-11"}, headers=auth_headers).json()
    assert d["picked"] is False

    local_db.close_run(week["id"], "test")
    res = client.put(url, json={"date": "2026-12-10"}, headers=auth_headers)
    assert res.status_code == 409
    assert client.get(url, headers=auth_headers).json()["closed"] is True


def test_old_runs_from_friday_rule_week_follow_new_rule(
    client: TestClient, auth_headers: H, monkeypatch: pytest.MonkeyPatch
) -> None:
    """12/12 KHW: 같은 주가 PC마다 12/5~11·12/7~13으로 달리 보이던 것.
    금요일 마감 규칙이 생긴 주(12/11 금)부터는 마감 전 옛 실행(월~일)도 토~금으로 맞춘다.
    그 전 주(시연용 11월 주차)와 마감한 주는 그대로 둔다."""
    from app.core import holidays
    from app.core.storage import local_db

    monkeypatch.setattr(holidays, "fetch_year", lambda year: {})
    monkeypatch.setattr(holidays, "_write_cache", lambda year, d: None)
    rows = [
        ("2026-11-23", "2026-11-29"),  # 11월 4주차 옛 실행 (시연용)
        ("2026-12-07", "2026-12-13"),  # 12월 2주차 옛 실행
        ("2026-12-14", "2026-12-20"),  # 12월 3주차 옛 실행, 마감함
    ]
    ids = []
    with local_db.connect() as conn:
        for start, end in rows:
            cur = conn.execute(
                "INSERT INTO weekly_run (reference_date, period_start, period_end, week_label,"
                " created_at) VALUES (?, ?, ?, '가상', '2026-12-07T00:00:00+09:00')",
                (start, start, end),
            )
            ids.append(cur.lastrowid)
    local_db.close_run(ids[2], "test_admin")
    changed = local_db.refresh_open_periods()
    assert ids[1] in changed and ids[0] not in changed and ids[2] not in changed
    with local_db.connect() as conn:
        got = {
            r[0]: (r[1], r[2])
            for r in conn.execute("SELECT id, period_start, period_end FROM weekly_run")
        }
    assert got[ids[0]] == ("2026-11-23", "2026-11-29")
    assert got[ids[1]] == ("2026-12-05", "2026-12-11")
    assert got[ids[2]] == ("2026-12-14", "2026-12-20")
