"""누가 어느 법령 안내를 받았는지 Supabase 비공개 표 law_sent에 적기 (KHS, 12-11 HS 결정).

- 보고서 자동 생성 [Gmail 임시보관함에 넣기]가 고객사 메일을 넣은 뒤 부른다.
- 받는 고객사는 b1이 정한 값(law/customers.for_mail)을 그대로 쓴다. 새 판단 규칙은 없다.
- 고객사는 가명 ID만 보낸다. 이름·메일 본문은 보내지 않는다 (AGENTS.md 0-3).
- 팀원과 공유한다(12-11 HS): publishable 키로도 읽기·넣기·고치기가 된다(지우기는 막힘).
  secret 키가 있으면 그것을, 없으면 publishable 키를 쓴다.
  키가 없거나 실패해도 메일 작업은 막지 않는다.
- 읽기(12-11 HS "다른 사람도 같은 정보를 공유"): b1 law/customers.sent_before가 received()로
  "예전에 받은 고객사"에 더한다. PC가 달라도 같은 기록을 본다. 표 전체를 1분 동안 기억해 둔다.
- 표 정의: supabase/migrations/202612110000_private_law_sent.sql, 202612110100_share_law_sent.sql
"""

import re
import time
from datetime import date
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.storage import public_db

TABLE = "law_sent"


def law_key(name: str | None) -> str:
    return "".join((name or "").split())


def rows_for(
    run_id: int,
    week_label: str,
    laws: dict[str, tuple[str | None, date | None, str]],
    law_customers: dict[str, list[str]],
    got_mail: set[str],
) -> list[dict[str, Any]]:
    """{법령 id: [고객사 id]} 중 메일을 실제로 넣은 고객사만 줄로 만든다.

    laws = {법령 id: (법령명, 시행일, "new"|"reannounce")}. 법령명이 없으면 뺀다.
    """
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for lid, cids in law_customers.items():
        name, eff, kind = laws.get(lid, (None, None, ""))
        key = law_key(name)
        if not key or not kind:
            continue
        for cid in cids:
            if cid not in got_mail:
                continue
            out[(key, cid)] = {
                "week_label": week_label,
                "law_key": key,
                "customer_id": cid,
                "run_id": run_id,
                "law_id": lid,
                "law_name": name,
                "effective_at": eff.isoformat() if eff else None,
                "kind": kind,
            }
    return list(out.values())


def _key() -> str | None:
    st = get_settings()
    return st.supabase_service_role_key or st.supabase_anon_key or None


def record(rows: list[dict[str, Any]]) -> str:
    """적은 결과를 화면용 한 줄로 돌려준다. 예외를 밖으로 내보내지 않는다."""
    if not rows:
        return ""
    key = _key()
    url = get_settings().supabase_url
    if not (url and key):
        return "받은 법령 기록: Supabase 주소·키가 없어 건너뜀"
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates",
    }
    try:
        res = httpx.post(
            f"{url}/rest/v1/{TABLE}", headers=headers, json=rows, timeout=public_db.TIMEOUT
        )
        res.raise_for_status()
    except Exception as e:  # noqa: BLE001 - 기록 실패가 메일 작업을 막지 않게
        return f"받은 법령 기록 실패: {type(e).__name__}"
    return f"받은 법령 기록 {len(rows)}건 저장"


def read(law_name: str | None = None) -> list[dict[str, Any]]:
    """기록 읽기 (팀원 키로도 된다). law_name을 주면 그 법령만. 실패하면 빈 목록."""
    key = _key()
    url = get_settings().supabase_url
    if not (url and key):
        return []
    params = {"select": "*"}
    if law_name:
        params["law_key"] = f"eq.{law_key(law_name)}"
    try:
        res = httpx.get(
            f"{url}/rest/v1/{TABLE}",
            headers={"apikey": key, "Authorization": f"Bearer {key}"},
            params=params,
            timeout=public_db.TIMEOUT,
        )
        res.raise_for_status()
        data: list[dict[str, Any]] = res.json()
    except Exception:  # noqa: BLE001
        return []
    return data


_CACHE_SEC = 60.0
_cache: tuple[float, list[dict[str, Any]]] | None = None


def _all_cached() -> list[dict[str, Any]]:
    """표 전체(작은 표). 법령마다 부르지 않게 1분 기억한다. 실패도 1분 기억(화면이 안 느려지게)."""
    global _cache
    now = time.monotonic()
    if _cache is not None and now - _cache[0] < _CACHE_SEC:
        return _cache[1]
    rows = read()
    _cache = (now, rows)
    return rows


def clear_cache() -> None:
    global _cache
    _cache = None


_WEEK = re.compile(r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})주차")


def _week_order(label: str | None) -> tuple[int, int, int] | None:
    m = _WEEK.search(label or "")
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def received(law_name: str | None, law_id: str | None, before_week: str) -> set[str]:
    """이 법령을 before_week(보고 주차)보다 앞 주에 받은 고객사 (가명 ID). 기록이 없으면 빈 집합."""
    key = law_key(law_name)
    limit = _week_order(before_week)
    if limit is None or not (key or law_id):
        return set()
    out: set[str] = set()
    for r in _all_cached():
        if not ((key and r.get("law_key") == key) or (law_id and r.get("law_id") == law_id)):
            continue
        w = _week_order(r.get("week_label"))
        if w is not None and w < limit and r.get("customer_id"):
            out.add(str(r["customer_id"]))
    return out
