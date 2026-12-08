"""오늘 보고 기간 API: /collect가 주가 바뀌었는지 볼 때 쓴다 (12-04)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    ("today", "start", "end"),
    [
        # 12/7 KHW: 금요일 마감 → 수집 토~금. 월~금은 그 주, 토·일은 막 끝난 주
        (date(2026, 12, 4), "2026-11-28", "2026-12-04"),  # 금: 이번 주 (마감일)
        (date(2026, 12, 6), "2026-11-28", "2026-12-04"),  # 일: 막 끝난 주 = 금요일과 같은 회차
        (date(2026, 12, 7), "2026-12-05", "2026-12-11"),  # 월: 새 주 (토·일 자료 포함)
    ],
)
def test_today_period_follows_core_rule(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    today: date,
    start: str,
    end: str,
) -> None:
    from app.core.storage import local_db

    fixed = datetime(today.year, today.month, today.day, 10, tzinfo=ZoneInfo("Asia/Seoul"))
    monkeypatch.setattr(local_db, "now_kst", lambda: fixed)
    res = client.get("/api/b1/collect/period/today", headers=auth_headers).json()
    assert (res["period_start"], res["period_end"]) == (start, end)
