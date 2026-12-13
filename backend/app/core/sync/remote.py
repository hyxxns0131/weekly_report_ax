"""Supabase team_sync 표 읽기·쓰기 (core/sync, 12/12 HS).

publishable 키로도 읽기·넣기·고치기가 된다(지우기는 막힘, 지운 줄은 deleted = true).
secret 키가 있으면 그것을, 없으면 publishable 키를 쓴다 (law_sent와 같은 방식).
표 정의: supabase/migrations/202612120000_team_sync.sql
"""

from typing import Any

import httpx

from app.core.config import get_settings

TABLE = "team_sync"
TIMEOUT = 20.0
PAGE = 1000
BATCH = 200


def _key() -> str | None:
    st = get_settings()
    return st.supabase_service_role_key or st.supabase_anon_key or None


def configured() -> bool:
    return bool(get_settings().supabase_url and _key())


def _headers() -> dict[str, str]:
    key = _key() or ""
    return {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _url() -> str:
    return f"{get_settings().supabase_url}/rest/v1/{TABLE}"


def changed_since(since: str | None) -> list[dict[str, Any]]:
    """since(서버 시각, ISO) 이후에 바뀐 줄. None이면 전부."""
    out: list[dict[str, Any]] = []
    offset = 0
    while True:
        params = {
            "select": "tbl,gkey,data,deleted,updated_by,updated_at",
            "order": "updated_at.asc,tbl.asc,gkey.asc",
            "limit": str(PAGE),
            "offset": str(offset),
        }
        if since:
            params["updated_at"] = f"gte.{since}"
        res = httpx.get(_url(), headers=_headers(), params=params, timeout=TIMEOUT)
        res.raise_for_status()
        rows: list[dict[str, Any]] = res.json()
        out.extend(rows)
        if len(rows) < PAGE:
            return out
        offset += PAGE


def put(rows: list[dict[str, Any]]) -> None:
    headers = {**_headers(), "Prefer": "resolution=merge-duplicates,return=minimal"}
    for i in range(0, len(rows), BATCH):
        res = httpx.post(
            _url(),
            headers=headers,
            params={"on_conflict": "tbl,gkey"},
            json=rows[i : i + BATCH],
            timeout=TIMEOUT,
        )
        res.raise_for_status()
