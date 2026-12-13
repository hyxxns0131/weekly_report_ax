"""B2-07 팁 테스트 공통: 추가 주제 파일(data/b2_tip_topics.json)을 임시 폴더에 둔다.

진짜 data/ 폴더에 담당자가 추가한 주제가 있어도 테스트가 그 값을 읽거나 고치지 않게 한다.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from app.core.config import get_settings


@pytest.fixture(autouse=True)
def _tmp_topic_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("LOCAL_DB_PATH", str(tmp_path / "weekly.db"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
