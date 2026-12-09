"""B1-10 국가명 정규화 (목업: config/b1/countries.json)."""

import json
from functools import lru_cache

from app.core.config import REPO_ROOT

CONFIG = REPO_ROOT / "backend" / "config" / "b1" / "countries.json"


@lru_cache
def _aliases() -> dict[str, str]:
    data: dict[str, dict[str, str]] = json.loads(CONFIG.read_text(encoding="utf-8"))
    return data.get("aliases", {})


@lru_cache
def _names() -> frozenset[str]:
    data: dict[str, list[str]] = json.loads(CONFIG.read_text(encoding="utf-8"))
    return frozenset(data.get("names", []))


def known_country(raw: str | None) -> str | None:
    """아는 나라 이름이면 표준 이름, 모르면 None (12-09: 고객사 키워드 원산지 오타 확인용)."""
    name = normalize_country(raw.replace(" ", "")) if raw else None
    return name if name and (name in _names() or name in _aliases().values()) else None


def normalize_country(raw: str | None) -> str | None:
    if not raw:
        return None
    value = raw.strip()
    return _aliases().get(value, value)
