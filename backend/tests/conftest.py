"""공통 테스트 설정 (KHS). 가짜 관리자 계정과 임시 DB를 쓴다. 실제 .env 값은 쓰지 않는다."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TEST_USER = "test_admin"


@pytest.fixture(autouse=True)
def no_law_sent_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """테스트가 Supabase law_sent(팀 공유 기록)를 실제로 읽지 않게 한다 (12-11)."""
    from app.core.storage import law_sent

    law_sent.clear_cache()
    monkeypatch.setattr(law_sent, "read", lambda law_name=None: [])


@pytest.fixture(autouse=True)
def no_holiday_api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """테스트는 공휴일 API를 부르지 않는다 (공휴일 없음 = 마감 금요일). 필요한 테스트만 덮어쓴다."""
    from app.core import holidays

    monkeypatch.setattr(holidays, "_memory", {})
    monkeypatch.setattr(holidays, "fetch_year", lambda year: None)
    monkeypatch.setattr(holidays, "_cache_path", lambda: tmp_path / "holidays.json")
    monkeypatch.setattr(holidays, "_manual_path", lambda: tmp_path / "holidays_manual.json")
    monkeypatch.setattr(holidays, "_manual", None)
    # 직접 고른 마감일도 이 PC의 data/에서 읽지 않는다 (12-11 LSH 마감일 고르기)
    monkeypatch.setattr(holidays, "_deadline_path", lambda: tmp_path / "deadline_manual.json")
    monkeypatch.setattr(holidays, "_deadlines", None)


TEST_PASSWORD = "test-password-123"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("ADMIN_USERNAME", TEST_USER)
    monkeypatch.setenv("ADMIN_PASSWORD", TEST_PASSWORD)
    monkeypatch.setenv("AUTH_SECRET_KEY", "test-secret-key-for-pytest-only")
    monkeypatch.setenv("LOCAL_DB_PATH", str(tmp_path / "weekly.db"))
    monkeypatch.setenv("LLM_ENABLED", "false")

    from app.core.config import get_settings

    get_settings.cache_clear()
    from app.main import app

    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    res = client.post(
        "/api/core/auth/login", json={"username": TEST_USER, "password": TEST_PASSWORD}
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}
