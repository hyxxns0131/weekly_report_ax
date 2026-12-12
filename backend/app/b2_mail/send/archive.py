"""B2-08 담당자용 요약 메일 드라이브 보관 (SAMC 7번 답, 12/10 KHW A안).

- 올리는 곳: .env의 DRIVE_REPORTS_FOLDER_ID 아래 주마다 폴더 하나
  (이름 '월~마감일 주간 검역 보고', LSH 수집 원문 b1_select/collect/drive_raw.py와 같은 폴더).
- 올리는 것: **그 주 담당자용 요약 메일 1통만**
  (예: '2026년 12월 2주차 담당자용 요약 메일.txt').
  고객사 메일·보고서 파일은 올리지 않는다 (SAMC: "담당자용 요약 메일만, 주마다 하나").
- 언제: 이번 주 현황에서 [주차 마감]을 누르면 화면이 곧바로 이 저장을 부른다(자동 저장).
  실패해도 마감은 그대로이고, 마감 칸의 [다시 저장]으로 다시 한다.
- 승인했거나 '보냄' 체크한 담당자용 요약만 올린다.
  같은 이름이면 새 내용으로 바꾼다(드라이브가 옛 버전을 남김).
- 담당자용 요약이라 관련화주 실제 이름이 그대로 들어간다 (회사 드라이브, SAMC 요청).
- 보관 결과(성공·실패)는 보고서 저장 자리(weekly_report body_json의 "archive")에 남긴다.
- 12/10 전 버튼 방식(메일마다 [드라이브에 보관], 보고서.txt·고객사 파일)의 옛 파일은
  드라이브에 그대로 둔다.
"""

from datetime import date
from html import escape
from typing import Any

from pydantic import BaseModel

from app.b2_mail.draft.service import mail_config
from app.b2_mail.send import gmail_draft, mail_html
from app.core.config import get_settings
from app.core.gmail_client import GoogleAuthError
from app.core.period import shown_period
from app.core.schema import MailDraft, MailKind, MailStatus, ReportStatus
from app.core.storage import drive, local_db, repo
from app.core.storage.local_db import now_kst

NO_FOLDER = (
    "드라이브 보관 폴더가 설정되지 않았습니다(.env의 DRIVE_REPORTS_FOLDER_ID, KHS). "
    "아무것도 올리지 않았습니다."
)
NO_LOGIN = (
    "구글 드라이브에 올릴 권한이 없습니다. 오른쪽 위 [로그아웃] 뒤 [Google 계정으로 로그인]으로 "
    "다시 로그인하고 동의 화면의 모든 칸(드라이브 전체 포함)에 동의해 주세요."
)
NOT_APPROVED = (
    "담당자용 요약 메일을 승인하지 않아 드라이브에 저장하지 않았습니다. "
    "보고서·메일 → ② 메일 확인·승인에서 [승인]한 뒤 [다시 저장]해 주세요."
)
NO_STAFF = (
    "이 주의 담당자용 요약 메일이 없습니다. 보고서·메일에서 [메일 초안 만들기]를 먼저 해 주세요."
)
NO_RUN = "이 주차를 찾지 못했습니다."

TIME_FMT = "%Y-%m-%d %H:%M"
LOCK_REASON = "주차 마감 때 저장한 담당자용 요약 메일입니다. 고치지 말아 주세요."
HEAD_KEY = "padding:2px 12px 2px 0;color:#666;font-size:10pt"
HEAD_VAL = "padding:2px 0;font-size:10pt"


class ArchiveError(Exception):
    status = 502


class ArchiveRejected(ArchiveError):
    """보관할 수 없는 초안 (409)."""

    status = 409


class ArchiveNotReady(ArchiveError):
    """보관 폴더·구글 권한이 준비되지 않음 (503)."""

    status = 503


class ArchiveFailed(ArchiveError):
    """드라이브가 거부했거나 연결이 끊김 (502)."""

    status = 502


class ArchiveRecord(BaseModel):
    """담당자용 요약 저장 기록. 마지막 성공(name·link·시각)과 마지막 실패(error)를 따로 둔다."""

    name: str | None = None
    link: str | None = None
    archived_at: str | None = None
    archived_by: str | None = None
    error: str | None = None  # 마지막 시도가 실패했을 때만. 성공하면 지운다.


class ArchiveState(BaseModel):
    folder_set: bool  # 보관 폴더 ID가 있는지 (값은 내보내지 않는다)
    folder_name: str | None = None  # 이 주 폴더 이름
    file_name: str | None = None  # 올릴(올린) 파일 이름
    staff: ArchiveRecord | None = None


class HistoryItem(BaseModel):
    """프로그램 안 이력 한 줄: 주마다 담당자용 요약 메일 하나."""

    run_id: int
    week_label: str
    shown_start: str
    shown_end: str
    closed_at: str | None = None
    closed_by: str | None = None
    draft_id: int | None = None  # 담당자용 요약 초안 (없으면 None)
    subject: str | None = None
    status: str | None = None  # draft | approved | sent
    archive: ArchiveRecord | None = None


def _cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = mail_config()["archive"]
    return cfg


def folder_name(period_end: str) -> str:
    # 메일 부적합일자와 같은 표기 기간 월~마감일 (LSH drive_raw.week_folder와 같은 이름)
    start, end = (d.isoformat() for d in shown_period(date.fromisoformat(period_end)))
    return str(_cfg()["folder_name"]).format(start=start, end=end[5:])


def file_name(run: local_db.RunRow) -> str:
    return str(_cfg()["staff_file"]).format(week_label=run.week_label)


def _t(value: Any) -> str:
    return value.strftime(TIME_FMT) if value is not None else "-"


def mail_doc(d: MailDraft, run: local_db.RunRow, user: str) -> str:
    """드라이브에 올리는 HTML (드라이브가 구글 문서로 바꾼다, 12/10 KHW).

    머리(제목·주차·기간·상태·승인·마감·저장) + 메일 미리보기와 같은 본문(표·링크·굵은 글씨).
    글 파일(.txt)로 올리면 표가 '| 중국 | … |' 기호로 보여서 바꿨다.
    """
    status = "보냄 (주차 마감 체크)" if d.status == MailStatus.sent else "승인함"
    closed = (
        f"{run.closed_by} · {run.closed_at[:16].replace('T', ' ')}" if run.closed_at else "마감 전"
    )
    head = [
        ("제목", d.subject),
        ("주차", run.week_label),
        ("보고 기간", f"{run.shown_start} ~ {run.shown_end}"),
        ("상태", status),
        ("승인", f"{d.approved_by or '-'} · {_t(d.approved_at)}"),
        ("마감", closed),
        ("저장", f"{user} · {now_kst().strftime(TIME_FMT)}"),
    ]
    rows = "".join(
        f'<tr><td style="{HEAD_KEY}">{escape(k)}</td><td style="{HEAD_VAL}">{escape(v)}</td></tr>'
        for k, v in head
    )
    top = f'<table style="border-collapse:collapse">{rows}</table><hr>'
    page = mail_html.to_html(gmail_draft.body_of(d))
    return page.replace("<body>", f"<body>{top}", 1)


# ── 보관 기록 (weekly_report body_json의 "archive") ─────────


def _archive_of(saved: dict[str, Any]) -> dict[str, Any]:
    a: dict[str, Any] = saved.get("archive") or {}
    a.setdefault("staff", None)
    a.setdefault("confirmed", False)
    return a


def _write(run_id: int, staff: dict[str, Any], confirmed: bool | None = None) -> None:
    """보관 기록만 바꿔 다시 저장한다.

    그사이 바뀐 보고서 내용을 덮지 않게 저장 직전에 다시 읽는다.
    """
    saved = repo.get_report(run_id) or {}
    a = _archive_of(saved)
    a["staff"] = staff
    if confirmed is not None:
        a["confirmed"] = confirmed
    saved["archive"] = a
    status = ReportStatus.confirmed if a["confirmed"] else ReportStatus.draft
    repo.save_report(run_id, saved, status=status.value)


def _record(saved: dict[str, Any]) -> ArchiveRecord | None:
    staff = _archive_of(saved)["staff"]
    return ArchiveRecord(**staff) if staff else None


def _staff_draft(run_id: int) -> MailDraft | None:
    return next((d for d in repo.list_drafts(run_id) if d.kind == MailKind.staff_summary), None)


def state(run_id: int) -> ArchiveState:
    saved = repo.get_report(run_id) or {}
    run = local_db.get_run(run_id)
    return ArchiveState(
        folder_set=bool(get_settings().drive_reports_folder_id),
        folder_name=folder_name(run.period_end) if run else None,
        file_name=file_name(run) if run else None,
        staff=_record(saved),
    )


def history() -> list[HistoryItem]:
    """지난 주차마다 담당자용 요약 메일 한 줄 (최신 주가 먼저). 본문은 초안 목록에서 읽는다."""
    out: list[HistoryItem] = []
    for run in local_db.list_runs():
        d = _staff_draft(run.id)
        out.append(
            HistoryItem(
                run_id=run.id,
                week_label=run.week_label,
                shown_start=run.shown_start,
                shown_end=run.shown_end,
                closed_at=run.closed_at,
                closed_by=run.closed_by,
                draft_id=d.id if d else None,
                subject=d.subject if d else None,
                status=d.status.value if d else None,
                archive=_record(repo.get_report(run.id) or {}),
            )
        )
    return out


# ── 보관 ──────────────────────────────────────────────


def _fail(run_id: int, message: str) -> None:
    old = _record(repo.get_report(run_id) or {})
    rec = ArchiveRecord(**{**(old.model_dump() if old else {}), "error": message})
    _write(run_id, rec.model_dump())


def archive_week(run_id: int, user: str) -> ArchiveRecord:
    """그 주 담당자용 요약 메일 1통을 드라이브 주 폴더에 올린다 (주차 마감 때 자동, [다시 저장])."""
    run = local_db.get_run(run_id)
    if run is None:
        raise ArchiveRejected(NO_RUN)
    d = _staff_draft(run_id)
    if d is None:
        raise ArchiveRejected(NO_STAFF)
    try:
        if d.status not in (MailStatus.approved, MailStatus.sent):
            raise ArchiveRejected(NOT_APPROVED)
        root = get_settings().drive_reports_folder_id
        if not root:
            raise ArchiveNotReady(NO_FOLDER)
        try:
            folder = drive.ensure_folder(root, folder_name(run.period_end))
            f = drive.upload_file(
                folder,
                file_name(run),
                mail_doc(d, run, user),
                "text/html",
                replace=True,
                as_doc=True,
                lock=LOCK_REASON,
            )
        except GoogleAuthError as e:
            raise ArchiveNotReady(f"{NO_LOGIN} (사유: {e})") from e
        except drive.DriveError as e:
            raise ArchiveFailed(str(e)) from e
        except Exception as e:  # 연결 끊김·시간 초과 등: 마감 뒤 저장이라 500으로 끝나면 안 된다
            raise ArchiveFailed(
                f"드라이브 연결 실패({type(e).__name__}). 잠시 뒤 [다시 저장]해 주세요."
            ) from e
    except ArchiveError as e:
        _fail(run_id, str(e))
        raise
    at = now_kst().strftime(TIME_FMT)
    rec = ArchiveRecord(name=f.name, link=f.web_view_link, archived_at=at, archived_by=user)
    _write(run_id, rec.model_dump(), confirmed=True)
    return rec
