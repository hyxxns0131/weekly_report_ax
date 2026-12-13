"""로컬 SQLite 연결 (C-04). 테이블 정의는 schema.sql(KHS 고정)에만 있다.

담당자 모듈은 이 파일의 함수로만 읽고 쓴다. SQL을 각자 모듈에 직접 쓰지 않는다.
필요한 함수가 없으면 PR "변경 요청"에 적는다.
처음 만들기: `python -m app.core.storage.local_db --init` (backend 폴더에서)
"""

import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from app.core.config import get_settings
from app.core.period import ReportPeriod, friday_of, report_period, shown_period, week_label

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class RunRow(BaseModel):
    id: int
    reference_date: str
    period_start: str
    period_end: str
    week_label: str
    created_by: str | None
    created_at: str
    closed_by: str | None = None  # 주차 마감 (run_close, 12/7)
    closed_at: str | None = None
    # 표기 기간 (월~금, core/period.py). DB 칸이 아니라 읽을 때 period_end로 계산한다.
    shown_start: str = ""
    shown_end: str = ""


def now_kst() -> datetime:
    return datetime.now(ZoneInfo(get_settings().tz_name))


@contextmanager
def connect(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or get_settings().local_db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    with connect(db_path) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))


def _insert_run(period: ReportPeriod, reference_date: str, created_by: str | None) -> RunRow:
    created_at = now_kst().isoformat(timespec="seconds")
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO weekly_run (reference_date, period_start, period_end, week_label,"
            " created_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                reference_date,
                period.period_start.isoformat(),
                period.period_end.isoformat(),
                period.week_label,
                created_by,
                created_at,
            ),
        )
        run_id = cur.lastrowid
    run = get_run(int(run_id or 0))
    assert run is not None
    return run


def create_run(reference_date: str, created_by: str | None) -> RunRow:
    """기준일이 든 보고 기간으로 실행을 새로 만든다 (기준일을 직접 줄 때: 첫 주차·테스트)."""
    period = report_period(date.fromisoformat(reference_date))
    return _insert_run(period, reference_date, created_by)


def open_current_run(today: date, created_by: str | None) -> RunRow:
    """오늘 일할 주차 (12/7 KHW): 날짜로 정한다. 그 주 실행이 있으면 그것, 없으면 새로 만든다.

    월~금은 그 주, 토·일은 막 끝난 주 (core/period.py). 마감 여부와 상관없다:
    지난주가 마감 전이어도 이번 주가 열리고, 지난주는 목록에 "마감 전"으로 남는다.
    """
    refresh_open_periods()  # 달력을 새로 받아 공휴일이 바뀌었으면 마감 전 주부터 맞춘다
    period = report_period(today)
    existing = run_for_week(period.period_end)
    if existing is not None:
        return existing
    return _insert_run(period, today.isoformat(), created_by)


# 마감 기록(run_close)을 함께 읽는다.
_RUN_SELECT = (
    "SELECT w.*, c.closed_by, c.closed_at FROM weekly_run w"
    " LEFT JOIN run_close c ON c.run_id = w.id"
)


def _run_row(row: sqlite3.Row) -> RunRow:
    """옛 실행(월~일 저장)도 끝날의 금요일로 주차 이름·표기 기간을 다시 계산한다 (12/7)."""
    run = RunRow(**dict(row))
    end = date.fromisoformat(run.period_end)
    run.week_label = week_label(end)
    shown_start, shown_end = shown_period(end)
    run.shown_start = shown_start.isoformat()
    run.shown_end = shown_end.isoformat()
    return run


def get_run(run_id: int) -> RunRow | None:
    with connect() as conn:
        row = conn.execute(f"{_RUN_SELECT} WHERE w.id = ?", (run_id,)).fetchone()
    return _run_row(row) if row else None


def list_runs() -> list[RunRow]:
    """주차 드롭다운: 주마다 하나, 최신 주차가 먼저 (12/7 KHW).

    같은 주는 "그 주의 금요일"(friday_of)로 묶는다. 옛 실행(12/7~12/13, 월~일),
    새 실행(12/5~12/11, 토~금), 공휴일 주(12/19~12/24, 목 마감)가 모두 주마다 하나로 묶인다.
    같은 주에 실행이 여러 개면(#75 이전 자료) 가장 최근 것만 쓴다.
    """
    with connect() as conn:
        rows = conn.execute(f"{_RUN_SELECT} ORDER BY w.id DESC").fetchall()
    by_week: dict[date, RunRow] = {}
    for r in rows:
        run = _run_row(r)
        by_week.setdefault(friday_of(date.fromisoformat(run.period_end)), run)
    return [by_week[k] for k in sorted(by_week, reverse=True)]


def run_for_week(period_end: date) -> RunRow | None:
    """period_end와 같은 주(끝날의 금요일이 같은) 실행. 없으면 None."""
    friday = friday_of(period_end)
    for run in list_runs():
        if friday_of(date.fromisoformat(run.period_end)) == friday:
            return run
    return None


def latest_run() -> RunRow | None:
    """가장 최근 주차 (끝날이 가장 늦은 주, 같은 주면 나중에 만든 것)."""
    runs = list_runs()
    return runs[0] if runs else None


def close_run(run_id: int, closed_by: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO run_close (run_id, closed_by, closed_at) VALUES (?, ?, ?)",
            (run_id, closed_by, now_kst().isoformat(timespec="seconds")),
        )


FRIDAY_RULE_FROM = date(2026, 12, 11)  # 금요일 마감 규칙(12/7 결정)이 처음 적용된 주의 금요일


def refresh_open_periods() -> list[int]:
    """공휴일이 바뀌면 마감 전 주의 수집 기간을 다시 계산한다 (12/10 KHW).

    부르는 곳: 직접 넣기·지우기 직후, 오늘 주차 열기(open_current_run, 화면을 켤 때마다),
    마감 칸 읽기(deadline). 그래서 달력을 늦게 받았거나 임시공휴일이 새로 생겨도 맞춰진다.

    예: 금요일을 공휴일로 넣으면 그 주 수집 끝이 금 → 목, 다음 주 수집 시작이 토 → 금으로 바뀐다.
    마감한 주는 보낸 기록이라 그대로 둔다. 옛 실행(일요일 끝)은 금요일 마감 규칙이 생긴 주
    (FRIDAY_RULE_FROM) 전이면 건드리지 않고, 그 주부터는 새 규칙으로 맞춘다(12/12 KHW).
    바뀐 실행 id를 돌려준다.
    """
    changed: list[int] = []
    with connect() as conn:
        rows = conn.execute(
            "SELECT w.id, w.period_start, w.period_end FROM weekly_run w"
            " LEFT JOIN run_close c ON c.run_id = w.id WHERE c.run_id IS NULL"
        ).fetchall()
        for row in rows:
            end = date.fromisoformat(row["period_end"][:10])
            # 옛 실행(월~일 저장)은 그대로 둔다. 다만 금요일 마감 규칙(12/7)이 생긴 주부터는
            # 마감 전이면 새 규칙으로 맞춘다: PC마다 같은 주가 12/5~11·12/7~13으로 달리 보이던 것
            # (팀 공유는 기간을 PC마다 계산한다, 12/12 KHW).
            # 시연용 11월 주차(월~일)는 건드리지 않는다.
            if end.weekday() > 4 and friday_of(end) < FRIDAY_RULE_FROM:
                continue
            period = report_period(friday_of(end))
            new = (period.period_start.isoformat(), period.period_end.isoformat())
            if (row["period_start"], row["period_end"]) != new:
                conn.execute(
                    "UPDATE weekly_run SET period_start = ?, period_end = ? WHERE id = ?",
                    (*new, row["id"]),
                )
                changed.append(int(row["id"]))
    return changed


def reopen_run(run_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM run_close WHERE run_id = ?", (run_id,))


def count(table: str, run_id: int) -> int:
    """단계별 건수 (현황 화면용). table은 아래 허용 목록만."""
    queries = {
        "raw_item": "SELECT COUNT(*) FROM raw_item WHERE run_id = ?",
        "selection": "SELECT COUNT(*) FROM selection s JOIN raw_item r ON r.id = s.item_id"
        " WHERE r.run_id = ?",
        "customer_match": "SELECT COUNT(*) FROM customer_match m JOIN raw_item r"
        " ON r.id = m.item_id WHERE r.run_id = ?",
        "law_change_work": "SELECT COUNT(*) FROM law_change_work WHERE run_id = ?",
        "mail_draft": "SELECT COUNT(*) FROM mail_draft WHERE run_id = ?",
        "mail_sent": "SELECT COUNT(*) FROM mail_draft WHERE run_id = ? AND status = 'sent'",
    }
    with connect() as conn:
        return int(conn.execute(queries[table], (run_id,)).fetchone()[0])


# ── 현황·단계 바 건수 (C-06) ─────────────────────────

KEY_FIELDS = ("product_name_ko", "food_type_raw", "origin_country", "maker", "violation")
# '확인 필요' 빈칸은 메일로 가는 '관련' 항목만, 그 자료에 원래 있는 칸만 센다 (12/3 KHW).
# 부적합은 다섯 칸 모두, 검사지시는 위반 내역이 없는 자료라 그 칸을 빼고,
# 법령·정책 소식·기타는 이 칸들이 없는 자료라 세지 않는다 (매주 배너가 뜨던 문제).
FIELDS_BY_CATEGORY: dict[str, tuple[str, ...]] = {
    "unfit": KEY_FIELDS,
    "inspection_order": tuple(f for f in KEY_FIELDS if f != "violation"),
}


def _empties_sql() -> str:
    """관련 항목의 빈칸 수 (자료 종류별 칸만)."""
    cat = "COALESCE(s.final_category, s.ai_category)"
    cases = " ".join(
        f"WHEN '{c}' THEN " + " + ".join(f"(e.{f} IS NULL OR e.{f} = '')" for f in fields)
        for c, fields in FIELDS_BY_CATEGORY.items()
    )
    return f"CASE {cat} {cases} ELSE 0 END"


class RunCounts(BaseModel):
    raw_items: int = 0
    collect_failed: int = 0
    selected: int = 0
    review_needed: int = 0
    relevant: int = 0
    extracted: int = 0
    empty_fields: int = 0
    matches: int = 0
    # 이번 주 한눈에 (12/6, 현황 화면): 메일에 들어가는 '관련' 건 수·관련 고객사 수
    unfit: int = 0
    inspection: int = 0
    customers: int = 0
    laws: int = 0
    # 법령 개정 나누기 (12/8 KHW): 보고 기간 안 시행 / 기간 밖(재안내 후보). 시행일 없음은 기간 안
    laws_in: int = 0
    laws_out: int = 0
    law_mismatch: int = 0
    report_done: bool = False
    drafts: int = 0
    draft_warnings: int = 0
    approval_waiting: int = 0
    approved: int = 0
    sent: int = 0
    evaluated: bool = False


# 기간 안 = b1 result.in_period와 같은 규칙 (12/10, #127 뒤): 공포·고시일 기준,
# 공포일이 없으면 시행일, 둘 다 없으면 기간 안
_LAW_DAY = "COALESCE(l.promulgated_at, l.effective_at)"
_LAW_PERIOD = (
    "SELECT COUNT(*) FROM law_change_work l JOIN weekly_run w ON w.id = l.run_id"
    " WHERE l.run_id = :r"
)
_LAW_IN = (
    f"({_LAW_DAY} IS NULL OR substr({_LAW_DAY}, 1, 10)"
    " BETWEEN substr(w.period_start, 1, 10) AND substr(w.period_end, 1, 10))"
)


def run_counts(run_id: int) -> RunCounts:
    label = "COALESCE(s.final_label, s.ai_label)"
    category = "COALESCE(s.final_category, s.ai_category)"
    empties = _empties_sql()
    q: dict[str, str] = {
        "raw_items": "SELECT COUNT(*) FROM raw_item WHERE run_id = :r",
        "collect_failed": "SELECT COUNT(*) FROM collect_log"
        " WHERE run_id = :r AND status = 'failed'",
        "selected": "SELECT COUNT(*) FROM selection s JOIN raw_item r ON r.id = s.item_id"
        " WHERE r.run_id = :r",
        "review_needed": "SELECT COUNT(*) FROM selection s JOIN raw_item r ON r.id = s.item_id"
        f" WHERE r.run_id = :r AND {label} = 'review_needed'",
        "relevant": "SELECT COUNT(*) FROM selection s JOIN raw_item r ON r.id = s.item_id"
        f" WHERE r.run_id = :r AND {label} = 'relevant'",
        "extracted": "SELECT COUNT(*) FROM extracted_info e JOIN raw_item r ON r.id = e.item_id"
        " WHERE r.run_id = :r",
        "empty_fields": f"SELECT COALESCE(SUM({empties}), 0) FROM extracted_info e"
        " JOIN raw_item r ON r.id = e.item_id JOIN selection s ON s.item_id = e.item_id"
        f" WHERE r.run_id = :r AND {label} = 'relevant'",
        "matches": "SELECT COUNT(*) FROM customer_match m JOIN raw_item r ON r.id = m.item_id"
        " WHERE r.run_id = :r AND COALESCE(m.final_matched, m.ai_matched) = 1",
        "unfit": "SELECT COUNT(*) FROM selection s JOIN raw_item r ON r.id = s.item_id"
        f" WHERE r.run_id = :r AND {label} = 'relevant' AND {category} = 'unfit'",
        "inspection": "SELECT COUNT(*) FROM selection s JOIN raw_item r ON r.id = s.item_id"
        f" WHERE r.run_id = :r AND {label} = 'relevant' AND {category} = 'inspection_order'",
        # 관련 고객사도 부적합·검사지시와 같은 기준: 선별 '관련' 항목에 매칭된 고객사만 (#107)
        "customers": "SELECT COUNT(DISTINCT m.customer_id) FROM customer_match m"
        " JOIN raw_item r ON r.id = m.item_id JOIN selection s ON s.item_id = m.item_id"
        f" WHERE r.run_id = :r AND {label} = 'relevant'"
        " AND COALESCE(m.final_matched, m.ai_matched) = 1",
        "laws": "SELECT COUNT(*) FROM law_change_work WHERE run_id = :r",
        "laws_in": f"{_LAW_PERIOD} AND {_LAW_IN}",
        "laws_out": f"{_LAW_PERIOD} AND NOT {_LAW_IN}",
        "law_mismatch": "SELECT COUNT(*) FROM law_change_work WHERE run_id = :r"
        " AND crosscheck IN ('api_only', 'notice_only')",
        "report_done": "SELECT COUNT(*) FROM weekly_report WHERE run_id = :r",
        "drafts": "SELECT COUNT(*) FROM mail_draft WHERE run_id = :r",
        "draft_warnings": "SELECT COALESCE(SUM(json_array_length(warnings)), 0) FROM mail_draft"
        " WHERE run_id = :r AND status = 'draft'",
        "approval_waiting": "SELECT COUNT(*) FROM mail_draft"
        " WHERE run_id = :r AND status = 'draft'",
        "approved": "SELECT COUNT(*) FROM mail_draft WHERE run_id = :r AND status = 'approved'",
        "sent": "SELECT COUNT(*) FROM mail_draft WHERE run_id = :r AND status = 'sent'",
        "evaluated": "SELECT COUNT(*) FROM eval_result WHERE run_id = :r",
    }
    out: dict[str, int] = {}
    with connect() as conn:
        for k, sql in q.items():
            out[k] = int(conn.execute(sql, {"r": run_id}).fetchone()[0] or 0)
    return RunCounts(
        **{k: v for k, v in out.items() if k not in ("report_done", "evaluated")},
        report_done=out["report_done"] > 0,
        evaluated=out["evaluated"] > 0,
    )


class RunMail(BaseModel):
    """현황 화면 '사람이 확인할 일'에서 메일마다 보여 줄 것 (12/6). 본문·제목은 넣지 않는다."""

    id: int
    kind: str
    customer_id: str | None = None
    status: str
    warnings: int = 0
    dropped: bool = False  # 안내 대상에서 빠진 고객사 초안 (보내지 않음, 마감 체크에서 뺀다)


# b2_mail/draft/customer.py DROPPED_MARK와 같은 표시. core는 b2를 import하지 않아 글자로 맞춘다.
_DROPPED_MARK = "[대상 제외]"


def run_mails(run_id: int) -> list[RunMail]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, kind, customer_id, status, json_array_length(warnings) AS w,"
            " EXISTS (SELECT 1 FROM json_each(warnings) WHERE substr(value, 1, ?) = ?) AS dropped"
            " FROM mail_draft WHERE run_id = ? ORDER BY kind DESC, customer_id, id",
            (len(_DROPPED_MARK), _DROPPED_MARK, run_id),
        ).fetchall()
    return [
        RunMail(
            id=r["id"],
            kind=r["kind"],
            customer_id=r["customer_id"],
            status=r["status"],
            warnings=int(r["w"] or 0),
            dropped=bool(r["dropped"]),
        )
        for r in rows
    ]


# ── 알림 (C-06, DESIGN.md 3-2) ───────────────────────


def notice_laws(run_id: int) -> list[dict[str, object]]:
    """홈 '이번 주 알림'의 법령: 이번 주 새 법령만 (12/12 KHW).

    b1은 예전 규칙으로 저장한 행을 재안내 기록용으로 남겨 두고 읽을 때 거른다(law/notices.py
    live_laws). 알림도 같은 기준: 공포·고시일(없으면 시행일)이 지난 마감일(수집 시작 전날)
    ~ 이번 마감일 안, 둘 다 없으면 이번 주 (b1 result.in_period). 식약처 공지 행은 뺀다.
    """
    day = "COALESCE(l.promulgated_at, l.effective_at)"
    with connect() as conn:
        rows = conn.execute(
            "SELECT l.id, l.law_name, l.change_type, l.number, l.effective_at, l.ai_summary,"
            " l.final_summary, l.source_url, l.crosscheck, l.related_food_types"
            " FROM law_change_work l JOIN weekly_run w ON w.id = l.run_id"
            " WHERE l.run_id = ? AND COALESCE(l.kind, '') != '식약처 공지'"
            f" AND ({day} IS NULL OR substr({day}, 1, 10) BETWEEN"
            " date(substr(w.period_start, 1, 10), '-1 day') AND substr(w.period_end, 1, 10))"
            " ORDER BY l.effective_at DESC, l.id",
            (run_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def notice_inspections(run_id: int) -> list[dict[str, object]]:
    """통관단계 검사지시 중 관련·검토 필요 항목 + 추출 정보 + 관련 고객사(가명 ID)."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT r.id AS item_id, r.title, r.source, r.url, r.posted_at,"
            " e.origin_country, e.food_type_std, e.food_type_raw, e.product_name_ko,"
            " e.violation, e.period_start, e.period_end,"
            " (SELECT GROUP_CONCAT(m.customer_id) FROM customer_match m"
            "   WHERE m.item_id = r.id AND COALESCE(m.final_matched, m.ai_matched) = 1)"
            "   AS customers"
            " FROM raw_item r JOIN selection s ON s.item_id = r.id"
            " LEFT JOIN extracted_info e ON e.item_id = r.id"
            " WHERE r.run_id = ?"
            " AND COALESCE(s.final_category, s.ai_category) = 'inspection_order'"
            " AND COALESCE(s.final_label, s.ai_label) IN ('relevant', 'review_needed')"
            " ORDER BY r.posted_at DESC, r.id",
            (run_id,),
        ).fetchall()
    return [dict(r) for r in rows]


class NoticeState(BaseModel):
    notice_id: str
    run_id: int | None = None
    read_by: str | None = None
    read_at: str | None = None
    dismissed_by: str | None = None
    dismissed_at: str | None = None


def notice_states(ids: list[str]) -> dict[str, NoticeState]:
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    with connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM notice_state WHERE notice_id IN ({marks})", ids
        ).fetchall()
    return {r["notice_id"]: NoticeState(**dict(r)) for r in rows}


def mark_notice(notice_id: str, run_id: int | None, action: str, user: str) -> NoticeState:
    """action: read | dismiss. 지우면 읽음도 같이 남긴다. 이미 읽은 기록은 바꾸지 않는다."""
    at = now_kst().isoformat(timespec="seconds")
    with connect() as conn:
        conn.execute(
            "INSERT INTO notice_state (notice_id, run_id) VALUES (?, ?)"
            " ON CONFLICT(notice_id) DO NOTHING",
            (notice_id, run_id),
        )
        conn.execute(
            "UPDATE notice_state SET read_by = ?, read_at = ? WHERE notice_id = ?"
            " AND read_at IS NULL",
            (user, at, notice_id),
        )
        if action == "dismiss":
            conn.execute(
                "UPDATE notice_state SET dismissed_by = ?, dismissed_at = ? WHERE notice_id = ?",
                (user, at, notice_id),
            )
        row = conn.execute(
            "SELECT * FROM notice_state WHERE notice_id = ?", (notice_id,)
        ).fetchone()
    return NoticeState(**dict(row))


if __name__ == "__main__":
    if "--init" in sys.argv:
        init_db()
        print(f"로컬 DB를 만들었습니다: {get_settings().local_db_path}")
