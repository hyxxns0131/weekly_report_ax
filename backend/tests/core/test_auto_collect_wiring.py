"""main.py가 서버를 켤 때 b1 자동 수집 일꾼을 띄우고, 끌 때 멈추는지 (C-01, LSH #154 연결).

app.main은 처음 불러올 때 설정을 한 번 읽어 둔다(main.settings). 그래서 이 파일 맨 위에서
불러오지 않고, conftest client와 같은 가짜 관리자 값을 넣은 뒤 테스트 안에서 불러온다.
"""

import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import TEST_PASSWORD, TEST_USER


@pytest.fixture(autouse=True)
def _temp_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """conftest client와 같은 임시 DB·설정 (다른 테스트에 설정 캐시가 남지 않게)."""
    monkeypatch.setenv("ADMIN_USERNAME", TEST_USER)
    monkeypatch.setenv("ADMIN_PASSWORD", TEST_PASSWORD)
    monkeypatch.setenv("AUTH_SECRET_KEY", "test-secret-key-for-pytest-only")
    monkeypatch.setenv("LOCAL_DB_PATH", str(tmp_path / "weekly.db"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_lifespan_starts_and_stops_auto_collect(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import main

    stop = threading.Event()
    calls: list[str] = []

    def fake_start() -> threading.Event:
        calls.append("start")
        return stop

    monkeypatch.setattr(main.b1_auto, "start", fake_start)
    with TestClient(main.app):
        assert calls == ["start"] and not stop.is_set()  # 켜져 있는 동안은 돈다
    assert stop.is_set()  # 서버가 꺼지면 멈춘다


def test_lifespan_without_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """테스트 중·B1_AUTO_COLLECT=off면 start()가 None → 그냥 켜지고 꺼진다."""
    from app import main

    monkeypatch.setattr(main.b1_auto, "start", lambda: None)
    with TestClient(main.app) as c:
        assert c.get("/api/core/health").status_code == 200


def test_real_start_does_not_spawn_in_pytest() -> None:
    """진짜 start()도 pytest 안에서는 일꾼을 띄우지 않는다 (실제 사이트를 부르지 않게)."""
    from app import main

    assert main.b1_auto.start() is None
