"""공유할 로컬 표와 설정 파일 목록, PC가 달라도 같은 열쇠(gkey) 만들기 (core/sync, 12/12 HS).

- 주차 번호(run_id)·초안 번호(draft_id)는 PC마다 다르다. 올릴 때는 주차 열쇠(period 칸,
  값은 'W' + 그 주 금요일, 주차 드롭다운과 같은 묶음)와
  초안 열쇠(draft)로 바꾸고, 받을 때는 이 PC의 번호로 되돌린다.
- 표 순서가 곧 적용 순서다(부모 표 먼저). 지우기는 거꾸로 한다.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.period import friday_of

SEP = "|"


@dataclass(frozen=True)
class Spec:
    table: str
    keys: tuple[str, ...]  # 올린 줄(payload)에서 gkey를 만드는 칸 (바꾼 뒤 이름)
    pk: tuple[str, ...]  # 로컬 기본 키
    auto_id: bool = False  # id가 PC마다 다른 자동 번호면 True (올리지 않음)
    run_col: str | None = None  # run_id 칸 → period
    draft_col: str | None = None  # draft_id 칸 → draft
    skip: tuple[str, ...] = field(default_factory=tuple)


SPECS: tuple[Spec, ...] = (
    Spec("weekly_run", ("period",), ("id",), auto_id=True),
    Spec("run_close", ("period",), ("run_id",), run_col="run_id"),
    Spec("raw_item", ("id",), ("id",), run_col="run_id"),
    Spec("selection", ("item_id",), ("item_id",)),
    Spec("extracted_info", ("item_id",), ("item_id",)),
    Spec("customer_match", ("item_id", "customer_id"), ("item_id", "customer_id")),
    Spec("law_change_work", ("period", "id"), ("id", "run_id"), run_col="run_id"),
    Spec("weekly_report", ("period",), ("run_id",), run_col="run_id"),
    Spec("mail_draft", ("period", "kind", "customer_id"), ("id",), auto_id=True, run_col="run_id"),
    Spec(
        "mail_approval",
        ("draft", "approved_at", "approved_by"),
        ("id",),
        auto_id=True,
        draft_col="draft_id",
    ),
    Spec(
        "mail_draft_history",
        ("draft", "edited_at", "edited_by"),
        ("id",),
        auto_id=True,
        draft_col="draft_id",
    ),
    Spec("eval_result", ("period", "golden_week"), ("run_id", "golden_week"), run_col="run_id"),
    Spec("reported_law", ("law_id",), ("law_id",), run_col="run_id"),
    Spec("collect_log", ("period", "source"), ("run_id", "source"), run_col="run_id"),
    Spec("notice_state", ("notice_id",), ("notice_id",), run_col="run_id"),
)

BY_NAME = {s.table: s for s in SPECS}

# 공유하는 설정 파일 (data/). 이 PC만의 것(ai_settings·connections·자동 작업 상태·공휴일 캐시)과
# 드라이브로 이미 공유하는 직접 넣은 화주(b1_customers_manual.json)는 뺀다.
FILES: tuple[str, ...] = (
    "b1_summaries.json",
    "b1_reannounce.json",
    "b1_law_watch.json",
    "b1_law_targets.json",
    "b1_law_customers.json",
    "b1_law_customers_kept.json",
    "b1_law_customers_ai.json",
    "holidays_manual.json",
    "deadline_manual.json",
    "b2_tip_topics.json",
)
# 맨 위 열쇠가 주차 번호(run_id)인 파일
RUN_KEYED = {
    "b1_reannounce.json",
    "b1_law_customers.json",
    "b1_law_customers_kept.json",
    "b1_law_customers_ai.json",
}
PERIOD_PREFIX = "p:"


def file_path(name: str) -> Path:
    st = get_settings()
    if name == "b2_tip_topics.json":  # tips/topics.py는 DB 옆 폴더에 둔다
        return Path(st.local_db_path).parent / name
    return Path(st.data_dir) / name


def gkey_of(spec: Spec, payload: dict[str, Any]) -> str:
    return SEP.join("" if payload.get(k) is None else str(payload.get(k)) for k in spec.keys)


def keys_of(spec: Spec, gkey: str) -> dict[str, Any]:
    """gkey를 칸으로 되돌린다(지운 줄은 내용 없이 gkey만 온다). draft 칸은 3조각이다."""
    parts = gkey.split(SEP)
    out: dict[str, Any] = {}
    i = 0
    for k in spec.keys:
        n = 3 if k == "draft" else 1
        out[k] = SEP.join(parts[i : i + n])
        i += n
    return out


def week_key(period_end: str) -> str:
    """같은 주 = 끝날의 금요일 (local_db.list_runs 주차 드롭다운과 같은 묶음, 12/12).

    시작일은 만든 날·공휴일에 따라 PC마다 달라질 수 있어서 쓰지 않는다.
    """
    return "W" + friday_of(date.fromisoformat(str(period_end)[:10])).isoformat()


# ── 주차·초안 번호 바꾸기 ─────────────────────────────────────
class Ids:
    """이 PC의 run_id ↔ 주차 시작일, draft_id ↔ 초안 열쇠."""

    def __init__(self, c: sqlite3.Connection) -> None:
        self.c = c
        self.reload()

    def reload(self) -> None:
        self.run_period: dict[int, str] = {}
        self.period_run: dict[str, int] = {}
        for r in self.c.execute("SELECT id, period_end FROM weekly_run ORDER BY id"):
            wk = week_key(str(r[1]))
            self.run_period[int(r[0])] = wk
            self.period_run[wk] = int(r[0])  # 같은 주가 여럿이면 마지막 것(드롭다운과 같음)
        self.draft_key: dict[int, str] = {}
        self.key_draft: dict[str, int] = {}
        for r in self.c.execute("SELECT id, run_id, kind, customer_id FROM mail_draft ORDER BY id"):
            period = self.run_period.get(int(r[1]), "")
            k = SEP.join([period, str(r[2]), r[3] or ""])
            self.draft_key[int(r[0])] = k
            self.key_draft[k] = int(r[0])


def to_payload(spec: Spec, row: dict[str, Any], ids: Ids) -> dict[str, Any] | None:
    d = dict(row)
    if spec.table == "weekly_run":
        rid = int(d.pop("id"))
        if ids.period_run.get(ids.run_period[rid]) != rid:
            return None  # 같은 주의 옛 실행은 올리지 않는다
        d["period"] = ids.run_period[rid]
        return d
    if spec.auto_id:
        d.pop("id", None)
    if spec.run_col:
        rid = d.pop(spec.run_col, None)
        if rid is None:
            d["period"] = None
        else:
            period = ids.run_period.get(int(rid))
            if period is None:
                return None
            d["period"] = period
    if spec.draft_col:
        did = d.pop(spec.draft_col, None)
        key = ids.draft_key.get(int(did)) if did is not None else None
        if key is None:
            return None
        d["draft"] = key
    for k in spec.skip:
        d.pop(k, None)
    return d


def local_rows(c: sqlite3.Connection, spec: Spec, ids: Ids) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    order = " ORDER BY id" if spec.auto_id else ""
    for r in c.execute(f"SELECT * FROM {spec.table}{order}"):  # noqa: S608 (표 이름은 SPECS 값)
        p = to_payload(spec, dict(r), ids)
        if p is not None:
            out[gkey_of(spec, p)] = p
    return out


def _columns(c: sqlite3.Connection, table: str) -> list[str]:
    return [str(r[1]) for r in c.execute(f"PRAGMA table_info({table})")]


def _back(spec: Spec, payload: dict[str, Any], ids: Ids) -> dict[str, Any] | None:
    """받은 줄을 이 PC 칸으로 되돌린다. 주차·초안이 이 PC에 없으면 None."""
    d = dict(payload)
    if spec.run_col:
        period = d.pop("period", None)
        if period is None:
            d[spec.run_col] = None
        else:
            rid = ids.period_run.get(str(period))
            if rid is None:
                return None
            d[spec.run_col] = rid
    if spec.draft_col:
        did = ids.key_draft.get(str(d.pop("draft", "")))
        if did is None:
            return None
        d[spec.draft_col] = did
    return d


def _match_where(spec: Spec, d: dict[str, Any]) -> tuple[str, list[Any]]:
    """gkey 칸(이 PC 칸 이름)으로 로컬 줄 찾기."""
    cols: list[str] = []
    for k in spec.keys:
        if k == "period":
            cols.append(spec.run_col or "run_id")
        elif k == "draft":
            cols.append(spec.draft_col or "draft_id")
        else:
            cols.append(k)
    where = " AND ".join(f"IFNULL({col}, '') = IFNULL(?, '')" for col in cols)
    return where, [d.get(col) for col in cols]


def apply_upsert(c: sqlite3.Connection, spec: Spec, payload: dict[str, Any], ids: Ids) -> bool:
    if spec.table == "weekly_run":  # 그 주가 이 PC에 있으면 그대로 둔다(기간은 PC마다 계산)
        if str(payload.get("period")) in ids.period_run:
            return True
        cols = ["reference_date", "period_start", "period_end", "week_label", "created_by"]
        cols.append("created_at")
        c.execute(
            f"INSERT INTO weekly_run ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",  # noqa: S608
            [payload.get(k) for k in cols],
        )
        return True
    d = _back(spec, payload, ids)
    if d is None:
        return False
    have = set(_columns(c, spec.table))
    d = {k: v for k, v in d.items() if k in have and not (spec.auto_id and k == "id")}
    for k, v in d.items():
        if isinstance(v, dict | list):
            d[k] = json.dumps(v, ensure_ascii=False)
    if spec.auto_id:
        where, args = _match_where(spec, d)
        r = c.execute(f"SELECT id FROM {spec.table} WHERE {where}", args).fetchone()  # noqa: S608
        if r:
            sets = ", ".join(f"{k} = ?" for k in d)
            c.execute(f"UPDATE {spec.table} SET {sets} WHERE id = ?", [*d.values(), r[0]])  # noqa: S608
        else:
            cols = ", ".join(d)
            marks = ", ".join("?" for _ in d)
            c.execute(f"INSERT INTO {spec.table} ({cols}) VALUES ({marks})", list(d.values()))  # noqa: S608
        return True
    cols = ", ".join(d)
    marks = ", ".join("?" for _ in d)
    rest = [k for k in d if k not in spec.pk]
    tail = (
        f"DO UPDATE SET {', '.join(f'{k} = excluded.{k}' for k in rest)}" if rest else "DO NOTHING"
    )
    c.execute(
        f"INSERT INTO {spec.table} ({cols}) VALUES ({marks})"  # noqa: S608
        f" ON CONFLICT({', '.join(spec.pk)}) {tail}",
        list(d.values()),
    )
    return True


def apply_delete(c: sqlite3.Connection, spec: Spec, payload: dict[str, Any], ids: Ids) -> bool:
    if spec.table == "weekly_run":  # 주차는 지우지 않는다
        return False
    d = _back(spec, payload, ids)
    if d is None:
        return False
    where, args = _match_where(spec, d)
    c.execute(f"DELETE FROM {spec.table} WHERE {where}", args)  # noqa: S608
    return True


# ── 설정 파일 ─────────────────────────────────────────────
def read_file(name: str, ids: Ids) -> Any | None:
    path = file_path(name)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if name in RUN_KEYED and isinstance(data, dict):
        out: dict[str, Any] = {}
        for k, v in data.items():
            period = ids.run_period.get(int(k)) if str(k).isdigit() else None
            out[PERIOD_PREFIX + period if period else str(k)] = v
        return out
    return data


def write_file(name: str, data: Any, ids: Ids) -> None:
    if name in RUN_KEYED and isinstance(data, dict):
        # 받은 내용에 없는 이 PC 주차 값은 남긴다(옛 방식 PC가 보낸 열쇠를 못 읽어도 지워지지 않게)
        mine = read_file(name, ids)
        back: dict[str, Any] = {}
        if isinstance(mine, dict):
            for k, v in mine.items():
                if str(k).startswith(PERIOD_PREFIX):
                    rid = ids.period_run.get(str(k)[len(PERIOD_PREFIX) :])
                    if rid is not None:
                        back[str(rid)] = v
                else:
                    back[str(k)] = v
        for k, v in data.items():
            if str(k).startswith(PERIOD_PREFIX):
                rid = ids.period_run.get(str(k)[len(PERIOD_PREFIX) :])
                if rid is None:
                    continue
                back[str(rid)] = v
            else:
                back[str(k)] = v
        data = back
    path = file_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".sync")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


# ── 같은 주 실행 합치기 (12/12) ──────────────────────────────
# 예전 공유는 주차를 시작일로 맞춰서, 같은 주가 PC마다 둘로 갈라질 수 있었다(12/5~11과 12/7~13).
# 주차 드롭다운은 같은 주에서 번호가 가장 큰 실행만 보여 준다.
# 그래서 나머지 실행의 자료를 그쪽으로 옮긴다.
# 겹치는 줄(같은 법령·보고서·초안 등)은 보이는 실행 쪽 값을 남긴다.
_MOVE_IGNORE = ("law_change_work", "weekly_report", "collect_log", "eval_result", "run_close")
_MOVE_ALL = ("raw_item", "notice_state", "reported_law")


def merge_duplicate_weeks(c: sqlite3.Connection) -> dict[int, int]:
    """{옮긴 실행: 남긴 실행}. 없으면 빈 dict."""
    keep: dict[str, int] = {}
    rows = c.execute("SELECT id, period_end FROM weekly_run ORDER BY id").fetchall()
    for r in rows:
        keep[week_key(str(r[1]))] = int(r[0])
    moved: dict[int, int] = {}
    for r in rows:
        rid, canon = int(r[0]), keep[week_key(str(r[1]))]
        if rid == canon:
            continue
        moved[rid] = canon
        for t in _MOVE_ALL:
            c.execute(f"UPDATE {t} SET run_id = ? WHERE run_id = ?", (canon, rid))  # noqa: S608
        for t in _MOVE_IGNORE:
            c.execute(f"UPDATE OR IGNORE {t} SET run_id = ? WHERE run_id = ?", (canon, rid))  # noqa: S608
        for d in c.execute(
            "SELECT id, kind, customer_id FROM mail_draft WHERE run_id = ?", (rid,)
        ).fetchall():
            dup = c.execute(
                "SELECT 1 FROM mail_draft WHERE run_id = ? AND kind = ?"
                " AND IFNULL(customer_id, '') = IFNULL(?, '')",
                (canon, d[1], d[2]),
            ).fetchone()
            if not dup:
                c.execute("UPDATE mail_draft SET run_id = ? WHERE id = ?", (canon, d[0]))
    if moved:
        for name in RUN_KEYED:
            path = file_path(name)
            try:
                data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            changed = False
            for old, canon in moved.items():
                if str(old) in data:
                    data.setdefault(str(canon), data[str(old)])
                    changed = True
            if changed:
                tmp = path.with_suffix(path.suffix + ".sync")
                tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                tmp.replace(path)
    return moved
