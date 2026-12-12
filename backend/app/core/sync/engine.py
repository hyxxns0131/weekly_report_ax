"""PC끼리 작업 공유 (core/sync, 12/12 HS 결정, 팀원 요청 1~3단계).

10초마다 한 번:
1) 받기: Supabase team_sync에서 지난번 뒤로 바뀐 줄을 받아 이 PC의 DB·설정 파일에 넣는다.
   이 PC에서 고친 뒤 아직 올리지 않은 줄은 건드리지 않는다(이 PC 값이 이긴다).
   처음 맞추는 줄은 Supabase 값이 이긴다.
2) 올리기: 지난번 맞춘 뒤 이 PC에서 바뀐 줄·파일을 올린다. 지운 줄은 deleted = true.

고객사 이름은 가명 ID 표기([C001])로 바꿔 올리고, 받을 때 이 PC의 고객사 목록(드라이브)으로
되돌린다 (AGENTS.md 0-3, 12/12 HS "가명으로 올리기"). 고객사 목록을 못 읽으면 그 회차는 건너뛴다.
.env의 TEAM_SYNC=off이거나 Supabase 키가 없거나 테스트 중이면 돌지 않는다.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any

import httpx
from pydantic import BaseModel

from app.core import masking
from app.core.storage.local_db import connect, now_kst
from app.core.sync import remote
from app.core.sync.tables import (
    BY_NAME,
    FILES,
    SPECS,
    Ids,
    apply_delete,
    apply_upsert,
    keys_of,
    local_rows,
    merge_duplicate_weeks,
    read_file,
    write_file,
)

log = logging.getLogger(__name__)

ENV_SWITCH = "TEAM_SYNC"
INTERVAL_SEC = 10.0
OVERLAP_SEC = 60  # 늦게 들어간 줄을 놓치지 않게 지난 시각보다 조금 앞부터 다시 받는다
NAMES_TTL_SEC = 300.0
GONE = "×"
FORMAT = "2"  # 12/12: 주차 열쇠를 시작일 → 그 주 금요일로 바꿈. 바뀌면 맞춘 기록을 새로 시작한다
RETRY_SEC = 600  # 주차가 아직 없어 못 넣은 줄은 10분 안의 것만 다시 받는다
FILE_TBL = "file"

NameMap = Mapping[str, str | Sequence[str]]


class SyncStatus(BaseModel):
    enabled: bool
    message: str
    last_ok_at: str | None = None
    last_error: str | None = None
    pushed: int = 0  # 마지막 회차에 올린 줄
    pulled: int = 0  # 마지막 회차에 받은 줄
    version: int = 0  # 다른 PC 값을 받아 바뀔 때마다 1씩 오른다(화면 '새로 고침' 안내용)


_lock = threading.Lock()
_started = False
_status = SyncStatus(enabled=False, message="")
_names_cache: tuple[float, dict[str, Any]] | None = None
names_loader: Callable[[], NameMap] | None = None  # 테스트에서 바꿔 끼운다


def enabled() -> bool:
    if os.environ.get(ENV_SWITCH, "").strip().lower() in {"off", "false", "0"}:
        return False
    return remote.configured()


def status() -> SyncStatus:
    st = _status.model_copy()
    st.enabled = enabled()
    if not st.enabled:
        st.message = (
            ".env의 TEAM_SYNC=off라 이 PC만 써요."
            if os.environ.get(ENV_SWITCH, "").strip().lower() in {"off", "false", "0"}
            else ".env에 SUPABASE_URL과 키가 없어 이 PC만 써요."
        )
    return st


# ── 고객사 이름 가리기 ───────────────────────────────────────
def _names() -> NameMap:
    global _names_cache
    if names_loader is not None:
        return names_loader()
    now = time.monotonic()
    if _names_cache and now - _names_cache[0] < NAMES_TTL_SEC:
        return _names_cache[1]
    from app.b1_select.match.customers import names

    got: dict[str, Any] = dict(names())
    _names_cache = (now, got)
    return got


def _unmask_text(text: str, names: NameMap) -> str:
    for cid, value in names.items():
        tok = masking.token(cid)
        if tok in text:
            first = value if isinstance(value, str) else next(iter(value), "")
            if first:
                text = text.replace(tok, first)
    return text


def _unmask(data: Any, names: NameMap) -> Any:
    if isinstance(data, str):
        return _unmask_text(data, names)
    if isinstance(data, Mapping):
        return {k: _unmask(v, names) for k, v in data.items()}
    if isinstance(data, list | tuple):
        return [_unmask(v, names) for v in data]
    return data


def _hash(data: Any) -> str:
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


# ── 로컬 상태 ─────────────────────────────────────────────
def _meta(c: sqlite3.Connection, key: str) -> str | None:
    r = c.execute("SELECT value FROM sync_meta WHERE key = ?", (key,)).fetchone()
    return str(r[0]) if r else None


def _set_meta(c: sqlite3.Connection, key: str, value: str) -> None:
    c.execute(
        "INSERT INTO sync_meta (key, value) VALUES (?, ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def _pc_id(c: sqlite3.Connection) -> str:
    pid = _meta(c, "pc_id")
    if not pid:
        pid = secrets.token_hex(4)
        _set_meta(c, "pc_id", pid)
    return pid


def _state(c: sqlite3.Connection) -> dict[tuple[str, str], str]:
    return {(str(r[0]), str(r[1])): str(r[2]) for r in c.execute("SELECT * FROM sync_state")}


def _set_state(c: sqlite3.Connection, tbl: str, gkey: str, h: str) -> None:
    c.execute(
        "INSERT INTO sync_state (tbl, gkey, hash) VALUES (?, ?, ?)"
        " ON CONFLICT(tbl, gkey) DO UPDATE SET hash = excluded.hash",
        (tbl, gkey, h),
    )


def _snapshot(c: sqlite3.Connection, ids: Ids, names: NameMap) -> dict[tuple[str, str], Any]:
    """지금 이 PC의 공유 대상 전부 (가린 값)."""
    snap: dict[tuple[str, str], Any] = {}
    for spec in SPECS:
        for gkey, payload in local_rows(c, spec, ids).items():
            snap[(spec.table, gkey)] = masking.mask_data(payload, names)
    for name in FILES:
        data = read_file(name, ids)
        if data is not None:
            snap[(FILE_TBL, name)] = masking.mask_data(data, names)
    return snap


# ── 한 회차 ───────────────────────────────────────────────
def _order(tbl: str) -> int:
    if tbl == FILE_TBL:
        return len(SPECS)
    return [s.table for s in SPECS].index(tbl) if tbl in BY_NAME else len(SPECS) + 1


def _pull(c: sqlite3.Connection, names: NameMap) -> int:
    since = _meta(c, "cursor")
    if since:
        since = (datetime.fromisoformat(since) - timedelta(seconds=OVERLAP_SEC)).isoformat()
    rows = remote.changed_since(since)
    if not rows:
        return 0
    newest = max(str(r["updated_at"]) for r in rows)
    ids = Ids(c)
    state = _state(c)
    snap = _snapshot(c, ids, names)
    todo: list[dict[str, Any]] = []
    for r in rows:
        key = (str(r["tbl"]), str(r["gkey"]))
        remote_h = GONE if r.get("deleted") else _hash(r.get("data"))
        saved = state.get(key)
        local_h = _hash(snap[key]) if key in snap else GONE
        if saved is not None and local_h != saved:
            continue  # 이 PC에서 고친 뒤 아직 안 올림 → 이 PC 값이 이긴다
        if remote_h == local_h:
            _set_state(c, key[0], key[1], local_h)
            continue
        todo.append(r)
    # 넣기는 부모 표부터, 지우기는 자식 표부터
    ups = sorted((r for r in todo if not r.get("deleted")), key=lambda r: _order(str(r["tbl"])))
    dels = sorted((r for r in todo if r.get("deleted")), key=lambda r: -_order(str(r["tbl"])))
    changed = 0
    done: list[dict[str, Any]] = []
    failed_at: list[str] = []
    for r in [*dels, *ups]:
        tbl, gkey = str(r["tbl"]), str(r["gkey"])
        data = _unmask(r.get("data"), names)
        try:
            c.execute("SAVEPOINT sync_row")
            ok, retry = True, False
            if tbl == FILE_TBL:
                if not r.get("deleted") and gkey in FILES:
                    write_file(gkey, data, ids)
                else:
                    ok = False  # 파일은 지우지 않는다, 모르는 파일은 무시
            elif tbl in BY_NAME:
                spec = BY_NAME[tbl]
                if r.get("deleted"):
                    apply_delete(c, spec, keys_of(spec, gkey), ids)  # 이 PC에 없으면 지울 것도 없다
                elif not apply_upsert(c, spec, data, ids):
                    ok, retry = False, True  # 주차·초안이 아직 이 PC에 없음
                if tbl in {"weekly_run", "mail_draft"}:
                    ids.reload()
            else:
                ok = False  # 이 버전이 모르는 표(새 버전 PC가 올린 것)는 무시
            c.execute("RELEASE sync_row")
        except (sqlite3.Error, ValueError, TypeError, OSError) as e:
            c.execute("ROLLBACK TO sync_row")
            c.execute("RELEASE sync_row")
            log.warning("공유 받기 실패 %s %s: %s", tbl, gkey, e)
            ok, retry = False, False
        if ok:
            changed += 1
            done.append(r)
        elif retry:
            failed_at.append(str(r["updated_at"]))
    # 받은 뒤 지금 값으로 지문을 맞춘다(같은 값을 다시 올리지 않게)
    if done:
        ids.reload()
        snap = _snapshot(c, ids, names)
        for r in done:
            key = (str(r["tbl"]), str(r["gkey"]))
            _set_state(c, key[0], key[1], _hash(snap[key]) if key in snap else GONE)
        _after_files_changed({str(r["gkey"]) for r in done if r["tbl"] == FILE_TBL})
    # 못 넣은 줄(주차가 아직 없음 등)은 다음 회차에 다시 받는다
    recent = [
        t
        for t in failed_at
        if datetime.fromisoformat(newest) - datetime.fromisoformat(t) < timedelta(seconds=RETRY_SEC)
    ]
    _set_meta(c, "cursor", min(recent) if recent else newest)
    return changed


def _after_files_changed(names: set[str]) -> None:
    """메모리에 들고 있는 설정을 다시 읽게 한다."""
    if names & {"holidays_manual.json", "deadline_manual.json"}:
        from app.core import holidays

        holidays._manual = None  # noqa: SLF001
        holidays._deadlines = None  # noqa: SLF001


def _push(c: sqlite3.Connection, names: NameMap) -> int:
    ids = Ids(c)
    state = _state(c)
    snap = _snapshot(c, ids, names)
    pc = _pc_id(c)
    out: list[dict[str, Any]] = []
    new_state: list[tuple[str, str, str]] = []
    for key, data in snap.items():
        h = _hash(data)
        if state.get(key) != h:
            out.append(
                {"tbl": key[0], "gkey": key[1], "data": data, "deleted": False, "updated_by": pc}
            )
            new_state.append((key[0], key[1], h))
    for key, h in state.items():
        if h != GONE and key not in snap:
            out.append(
                {"tbl": key[0], "gkey": key[1], "data": {}, "deleted": True, "updated_by": pc}
            )
            new_state.append((key[0], key[1], GONE))
    if not out:
        return 0
    remote.put(out)
    for tbl, gkey, h in new_state:
        _set_state(c, tbl, gkey, h)
    return len(out)


def _prepare(c: sqlite3.Connection) -> None:
    """같은 주 실행을 하나로 합치고, 열쇠 방식이 바뀌었으면 맞춘 기록을 새로 시작한다."""
    merge_duplicate_weeks(c)
    if _meta(c, "format") != FORMAT:
        c.execute("DELETE FROM sync_state")
        c.execute("DELETE FROM sync_meta WHERE key = 'cursor'")
        _set_meta(c, "format", FORMAT)


def run_once() -> SyncStatus:
    """한 회차 받기 → 올리기. 다른 회차와 겹치지 않는다."""
    global _status
    if not enabled():
        return status()
    with _lock:
        # 고객사 목록을 못 읽어도 받기는 한다(가명 그대로 보인다). 올리기만 쉰다(실명이 새지 않게).
        names_error: str | None = None
        try:
            names = _names()
        except Exception as e:  # noqa: BLE001 (드라이브·설정 오류 종류가 많다)
            names, names_error = {}, str(e)
        try:
            with connect() as c:
                _prepare(c)
            with connect() as c:
                pulled = _pull(c, names)
            pushed = 0
            if names_error is None:
                with connect() as c:
                    pushed = _push(c, names)
        except (httpx.HTTPError, sqlite3.Error, OSError, ValueError) as e:
            _status = _status.model_copy(update={"last_error": f"공유 실패: {e}"})
            log.warning("공유 실패: %s", e)
            return status()
        _status = _status.model_copy(
            update={
                "last_ok_at": now_kst().isoformat(timespec="seconds"),
                "last_error": (
                    "고객사 목록(구글 드라이브)을 못 읽어 받기만 하고 올리기는 쉬고 있어요: "
                    + names_error
                    if names_error
                    else None
                ),
                "pushed": pushed,
                "pulled": pulled,
                "version": _status.version + (1 if pulled else 0),
                "message": "팀 공유 켜짐 (Supabase)",
            }
        )
        return status()


def _loop(stop: threading.Event) -> None:
    while not stop.is_set():
        run_once()
        stop.wait(INTERVAL_SEC)


def start() -> threading.Event | None:
    """서버가 켜질 때 한 번 부른다 (main.py lifespan). 테스트 중이거나 꺼져 있으면 None."""
    global _started
    if _started or not enabled() or "PYTEST_CURRENT_TEST" in os.environ:
        return None
    _started = True
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop,), name="team-sync", daemon=True).start()
    return stop
