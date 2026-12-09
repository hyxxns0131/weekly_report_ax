"""공휴일 (마감 = 그 주 마지막 평일, SAMC 12/10). core/period.py가 쓴다.

- 출처: 공공데이터포털 한국천문연구원 특일 정보 getRestDeInfo (대체공휴일 포함).
  키는 기존 DATA_GO_KR_SERVICE_KEY를 그대로 쓴다 (LSH 12/10 활용신청 승인·호출 확인).
- 한 해를 한 번에 받아(달마다 12번) data/holidays.json에 캐시한다.
- API를 못 부르거나(키 없음·연결 실패) 그해 자료가 아직 없으면(0건)
  캐시하지 않고 빈 목록을 돌려준다.
  → 마감은 금요일로 둔다 (period.py). 다음에 부를 때 다시 받아 본다.
- 같은 프로그램 안에서 못 받은 해는 다시 부르지 않는다 (화면마다 12번씩 부르지 않게).
"""

import json
import logging
import os
from datetime import date
from typing import Any

import httpx

from app.core.config import get_settings

URL = "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo"
TIMEOUT = 5.0

log = logging.getLogger(__name__)
_memory: dict[int, set[date]] = {}  # 이번 실행에서 읽은 해 (못 받은 해는 빈 set)


def _cache_path() -> Any:
    return get_settings().data_dir / "holidays.json"


def _read_cache() -> dict[str, list[str]]:
    path = _cache_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("공휴일 캐시를 읽지 못했어요: %s", path)
        return {}
    return data if isinstance(data, dict) else {}


def _write_cache(year: int, days: set[date]) -> None:
    path = _cache_path()
    data = _read_cache()
    data[str(year)] = sorted(d.isoformat() for d in days)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        log.warning("공휴일 캐시를 저장하지 못했어요: %s", path)


def _items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """response.body.items.item: 한 건이면 dict, 여러 건이면 list, 없으면 빈 문자열."""
    items = payload.get("response", {}).get("body", {}).get("items") or {}
    item = items.get("item") if isinstance(items, dict) else None
    if isinstance(item, dict):
        return [item]
    return item if isinstance(item, list) else []


def _day(item: dict[str, Any]) -> date | None:
    """locdate 20261225 (숫자) → date. 쉬는 날(isHoliday=Y)만."""
    if str(item.get("isHoliday", "Y")).upper() != "Y":
        return None
    raw = str(item.get("locdate", ""))
    if len(raw) != 8 or not raw.isdigit():
        return None
    return date(int(raw[:4]), int(raw[4:6]), int(raw[6:]))


def fetch_year(year: int) -> set[date] | None:
    """API로 한 해의 공휴일. 키가 없거나 한 달이라도 실패하면 None."""
    get_settings()  # .env를 os.environ에 올린다
    key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    if not key:
        return None
    days: set[date] = set()
    try:
        with httpx.Client(timeout=TIMEOUT) as client:
            for month in range(1, 13):
                res = client.get(
                    URL,
                    params={
                        "serviceKey": key,
                        "solYear": str(year),
                        "solMonth": f"{month:02d}",
                        "_type": "json",
                        "numOfRows": "50",
                    },
                )
                res.raise_for_status()
                days |= {d for i in _items(res.json()) if (d := _day(i)) is not None}
    except (httpx.HTTPError, ValueError):
        log.warning("공휴일 API를 부르지 못해 %s년 마감은 금요일로 둡니다", year)
        return None
    return days


def holidays(year: int) -> set[date]:
    """그해 공휴일. 캐시 → API 순. 못 받으면 빈 set (마감은 금요일)."""
    if year in _memory:
        return _memory[year]
    cached = _read_cache().get(str(year))
    if cached:
        days = {date.fromisoformat(d) for d in cached}
    else:
        fetched = fetch_year(year)
        days = fetched or set()
        if fetched:  # 0건이면 그해 자료가 아직 없는 것: 캐시하지 않고 다음 실행에 다시 받는다
            _write_cache(year, fetched)
    _memory[year] = days
    return days


def is_holiday(d: date) -> bool:
    return d in holidays(d.year)
