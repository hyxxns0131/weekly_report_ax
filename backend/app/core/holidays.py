"""공휴일 (마감 = 그 주 마지막 평일, SAMC 12/10). core/period.py가 쓴다.

- 출처: 공공데이터포털 한국천문연구원 특일 정보 getRestDeInfo (대체공휴일 포함).
  키는 기존 DATA_GO_KR_SERVICE_KEY를 그대로 쓴다 (LSH 12/10 활용신청 승인·호출 확인).
- 한 해를 한 번에 받아(달마다 12번) data/holidays.json에 이름과 함께 캐시한다.
  임시공휴일이 늦게 정해질 수 있어 **하루에 한 번** 다시 받는다.
  다시 받다 실패하면 캐시를 그대로 쓴다.
- 상태(status): ok(받음·캐시) / failed(키 없음·연결 실패, 캐시도 없음) / empty(응답은 왔는데
  그해 공휴일이 0개 = 아직 안 올라온 해). failed·empty면 API 공휴일은 없음으로 보고 금요일 마감.
- 담당자가 직접 넣은 공휴일(임시공휴일, 달력을 못 받은 해)은 data/holidays_manual.json에 둔다
  (12/10 KHW). 달력과 합쳐서 마감일·부적합일자에 바로 반영된다.
- 같은 날 같은 프로그램 안에서는 다시 부르지 않는다 (화면마다 12번씩 부르지 않게).
- 담당자가 그 주 마감일을 직접 고른 값은 data/deadline_manual.json에 {그 주 금요일: 마감일}로
  둔다 (12-11 LSH). core/period.deadline이 공휴일 계산보다 먼저 쓴다.
"""

import json
import logging
import os
from datetime import date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel

from app.core.config import get_settings

URL = "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo"
TIMEOUT = 5.0

log = logging.getLogger(__name__)
Status = Literal["ok", "failed", "empty"]
_memory: dict[int, "_Year"] = {}  # 이번 실행에서 읽은 해
_manual: dict[date, str] | None = None  # 직접 넣은 공휴일 (읽은 뒤 기억, 바꾸면 비움)
_deadlines: dict[date, date] | None = None  # 직접 고른 마감일 {그 주 금요일: 마감일}
DEFAULT_NAME = "공휴일"


class _Year(BaseModel):
    days: dict[date, str]  # 달력 공휴일 → 이름
    status: Status
    checked: date  # 이 날 받아 봤다 (하루에 한 번 다시)


def _cache_path() -> Any:
    return get_settings().data_dir / "holidays.json"


def _today() -> date:
    return datetime.now(ZoneInfo(get_settings().tz_name)).date()


def _manual_path() -> Any:
    return get_settings().data_dir / "holidays_manual.json"


def _read_json(path: Any) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.warning("공휴일 파일을 읽지 못했어요: %s", path)
        return {}
    return data if isinstance(data, dict) else {}


def _write_json(path: Any, data: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        log.warning("공휴일 파일을 저장하지 못했어요: %s", path)


def _read_cache(year: int) -> dict[date, str] | None:
    """캐시에서 그해 공휴일. 옛 모양(날짜 목록, 12/10 첫 버전)이면 이름은 '공휴일'."""
    raw = _read_json(_cache_path()).get(str(year))
    if isinstance(raw, list):
        return {date.fromisoformat(d): DEFAULT_NAME for d in raw} or None
    if isinstance(raw, dict):
        days = raw.get("days")
        if isinstance(days, dict) and days:
            return {date.fromisoformat(k): str(v) for k, v in days.items()}
    return None


def _write_cache(year: int, days: dict[date, str]) -> None:
    data = _read_json(_cache_path())
    data[str(year)] = {
        "fetched": _today().isoformat(),
        "days": {d.isoformat(): days[d] for d in sorted(days)},
    }
    _write_json(_cache_path(), data)


def _items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """response.body.items.item: 한 건이면 dict, 여러 건이면 list, 없으면 빈 문자열."""
    items = payload.get("response", {}).get("body", {}).get("items") or {}
    item = items.get("item") if isinstance(items, dict) else None
    if isinstance(item, dict):
        return [item]
    return item if isinstance(item, list) else []


def _name(item: dict[str, Any]) -> str:
    return str(item.get("dateName") or DEFAULT_NAME).strip() or DEFAULT_NAME


def _day(item: dict[str, Any]) -> date | None:
    """locdate 20261225 (숫자) → date. 쉬는 날(isHoliday=Y)만."""
    if str(item.get("isHoliday", "Y")).upper() != "Y":
        return None
    raw = str(item.get("locdate", ""))
    if len(raw) != 8 or not raw.isdigit():
        return None
    return date(int(raw[:4]), int(raw[4:6]), int(raw[6:]))


def fetch_year(year: int) -> dict[date, str] | None:
    """API로 한 해의 공휴일(날짜 → 이름). 키가 없거나 한 달이라도 실패하면 None, 없으면 빈 dict."""
    get_settings()  # .env를 os.environ에 올린다
    key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    if not key:
        return None
    days: dict[date, str] = {}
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
                for i in _items(res.json()):
                    if (d := _day(i)) is not None:
                        days[d] = _name(i)
    except (httpx.HTTPError, ValueError):
        log.warning("공휴일 API를 부르지 못해 %s년 마감은 금요일로 둡니다", year)
        return None
    return days


def _load(year: int) -> _Year:
    """그해 달력. 오늘 이미 받아 봤으면 기억한 것, 아니면 API → 실패하면 캐시."""
    today = _today()
    known = _memory.get(year)
    if known is not None and known.checked == today:
        return known
    fetched = fetch_year(year)
    if fetched:
        days = dict(fetched)
        _write_cache(year, days)
        state = _Year(days=days, status="ok", checked=today)
    else:
        cached = _read_cache(year)
        if cached:  # 다시 받기 실패·0건이어도 전에 받은 목록은 그대로 쓴다
            state = _Year(days=cached, status="ok", checked=today)
        else:
            status: Status = "empty" if fetched is not None else "failed"
            if fetched is None:
                log.warning("공휴일 API를 부르지 못해 %s년 마감은 금요일로 둡니다", year)
            state = _Year(days={}, status=status, checked=today)
    _memory[year] = state
    return state


def manual() -> dict[date, str]:
    """담당자가 직접 넣은 공휴일 (날짜 → 이름)."""
    global _manual
    if _manual is None:
        raw = _read_json(_manual_path())
        out: dict[date, str] = {}
        for k, v in raw.items():
            try:
                out[date.fromisoformat(k)] = str(v) or DEFAULT_NAME
            except ValueError:
                continue
        _manual = out
    return _manual


def _save_manual(days: dict[date, str]) -> None:
    global _manual
    _write_json(_manual_path(), {d.isoformat(): days[d] for d in sorted(days)})
    _manual = None


def add_manual(d: date, name: str) -> None:
    days = dict(manual())
    days[d] = name.strip() or DEFAULT_NAME
    _save_manual(days)


def remove_manual(d: date) -> bool:
    days = dict(manual())
    if d not in days:
        return False
    del days[d]
    _save_manual(days)
    return True


def _deadline_path() -> Any:
    return get_settings().data_dir / "deadline_manual.json"


def manual_deadlines() -> dict[date, date]:
    """담당자가 직접 고른 마감일 {그 주 금요일: 마감일}."""
    global _deadlines
    if _deadlines is None:
        out: dict[date, date] = {}
        for k, v in _read_json(_deadline_path()).items():
            try:
                out[date.fromisoformat(k)] = date.fromisoformat(str(v))
            except ValueError:
                continue
        _deadlines = out
    return _deadlines


def set_manual_deadline(friday: date, day: date | None) -> None:
    """그 주(금요일로 찾음) 마감일을 직접 고른다. None이면 지워서 자동 계산으로 돌린다."""
    global _deadlines
    days = dict(manual_deadlines())
    if day is None:
        days.pop(friday, None)
    else:
        days[friday] = day
    _write_json(_deadline_path(), {k.isoformat(): v.isoformat() for k, v in sorted(days.items())})
    _deadlines = days


def status(year: int) -> Status:
    """그해 달력 상태: ok(받음) / failed(연결 실패) / empty(그해 자료 아직 없음)."""
    return _load(year).status


def names(year: int) -> dict[date, tuple[str, bool]]:
    """그해 공휴일 → (이름, 직접 넣었는지). 같은 날이면 직접 넣은 이름이 이긴다."""
    out = {d: (n, False) for d, n in _load(year).days.items()}
    out.update({d: (n, True) for d, n in manual().items() if d.year == year})
    return out


def holidays(year: int) -> set[date]:
    """그해 공휴일(달력 + 직접 넣은 날). 달력을 못 받으면 직접 넣은 날만."""
    return set(_load(year).days) | {d for d in manual() if d.year == year}


def is_holiday(d: date) -> bool:
    return d in holidays(d.year)
