"""B2-08 확정 보고서·발송 메일 드라이브 보관 (RULES.md 8-5).

- 올리는 곳: .env의 DRIVE_REPORTS_FOLDER_ID 아래 주마다 폴더 하나
  (이름은 config/b2/mail.json archive).
- 올리는 것: 메일 1통 = 일반 글 파일 1개 (머리에 제목·상태·승인·발송 기록, 아래에 본문).
  담당자용 메일을 보관할 때 보고서(섹션 1~3)도 함께 올리고 보고서를 '확정'으로 표시한다.
- 승인했거나 발송한 초안만 보관한다. 같은 이름이면 새 내용으로 바꾼다(드라이브가 이전 버전을 남김).
- 고객사 파일 이름에는 가명 ID만 쓴다. 받는 사람 주소는 쓰지 않는다(사람 수만).
- 폴더 ID가 비었거나 구글 로그인·권한이 없으면 아무것도 올리지 않고 멈춘다(ArchiveNotReady).
- 보관 결과(성공·실패)는 보고서 저장 자리(weekly_report body_json의 "archive")에 남긴다.
  보관 전용 칸은 아직 없어 PM에게 변경 요청.
- 발송 기록은 여기서 절대 바꾸지 않는다: 보관이 실패해도 '발송함'은 그대로다.
"""

import re
from datetime import date
from typing import Any

from pydantic import BaseModel

from app.b2_mail.draft.customer import is_dropped
from app.b2_mail.draft.service import mail_config
from app.b2_mail.send import gmail_draft
from app.core.config import get_settings
from app.core.gmail_client import GoogleAuthError
from app.core.period import shown_period
from app.core.schema import MailDraft, MailKind, MailStatus, ReportStatus
from app.core.storage import drive, repo
from app.core.storage.local_db import now_kst

NO_FOLDER = (
    "드라이브 보관 폴더가 설정되지 않았습니다(.env의 DRIVE_REPORTS_FOLDER_ID, KHS). "
    "아무것도 올리지 않았습니다."
)
NO_LOGIN = (
    "구글 드라이브에 올릴 권한이 없습니다. KHS에게 구글 로그인(drive.file 권한)을 확인해 주세요."
)
NOT_APPROVED = "승인했거나 발송한 메일만 보관할 수 있습니다. 먼저 [승인]해 주세요."
DROPPED = "이번 주 안내 대상에서 빠진 고객사 초안이라 보관할 수 없습니다."
NO_REPORT = "이 주의 보고서가 없습니다. [보고서 조립] → [메일 초안 만들기]를 먼저 해 주세요."

TIME_FMT = "%Y-%m-%d %H:%M"
BOM = "﻿"  # 내려받아 메모장으로 열어도 한글이 깨지지 않게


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
    """파일 하나의 보관 기록. 마지막 성공(name·link·시각)과 마지막 실패(error)를 따로 둔다."""

    name: str | None = None
    link: str | None = None
    archived_at: str | None = None
    archived_by: str | None = None
    error: str | None = None  # 마지막 시도가 실패했을 때만. 성공하면 지운다.


class ArchiveState(BaseModel):
    folder_set: bool  # 보관 폴더 ID가 있는지 (값은 내보내지 않는다)
    folder_name: str | None = None
    report_confirmed: bool = False
    report: ArchiveRecord | None = None
    drafts: dict[str, ArchiveRecord] = {}  # 초안 ID → 기록


def _cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = mail_config()["archive"]
    return cfg


def _safe(text: str) -> str:
    """파일 이름에 넣을 가명 ID: 영문·숫자·_·-만 남긴다."""
    return re.sub(r"[^0-9A-Za-z_-]", "_", text) or "unknown"


def folder_name(saved: dict[str, Any]) -> str:
    # 메일 부적합일자와 같은 표기 기간 월~금 (수집 기간 토~금이 아님, core/period.py 12/7)
    start, end = (d.isoformat() for d in shown_period(date.fromisoformat(str(saved["period_end"]))))
    return str(_cfg()["folder_name"]).format(
        start=start, end=end[5:], week_label=saved.get("week_label", "")
    )


def file_name(d: MailDraft) -> str:
    cfg = _cfg()
    if d.kind == MailKind.staff_summary:
        return str(cfg["staff_file"])
    return str(cfg["customer_file"]).format(customer_id=_safe(d.customer_id or ""))


def _t(value: Any) -> str:
    return value.strftime(TIME_FMT) if value is not None else "-"


def mail_text(d: MailDraft, saved: dict[str, Any], user: str) -> str:
    staff = d.kind == MailKind.staff_summary
    if d.status == MailStatus.sent:
        status = "발송함 (이 프로그램에서 Gmail로 보냄)"
    else:
        status = "승인함 · 프로그램 발송 전 (직접 보냈다면 Gmail 보낸편지함에서 확인)"
    to = f"담당자 {len(gmail_draft.recipients(d))}명" if staff else "고객사 담당자 (주소 연결 전)"
    head = [
        f"제목: {d.subject}",
        "종류: "
        + ("담당자용 주간 요약 메일" if staff else f"고객사별 안내 메일 ({d.customer_id})"),
        f"상태: {status}",
        f"보고 기간: {saved['period_start']} ~ {saved['period_end']}",
        f"주차 표기: {saved.get('week_label', '-')}",
        f"받는 사람: {to}",
        f"승인: {d.approved_by or '-'} · {_t(d.approved_at)}",
        f"발송 시각: {_t(d.sent_at)}",
        f"Gmail 메일 ID: {d.gmail_message_id or '-'}",
        f"보관: {user} · {now_kst().strftime(TIME_FMT)}",
    ]
    return BOM + "\n".join([*head, "", "-" * 40, "", gmail_draft.body_of(d), ""])


def report_text(saved: dict[str, Any], user: str) -> str:
    head = [
        "주간 수입식품 검역 보고서 (확정본)",
        f"보고 기간: {saved['period_start']} ~ {saved['period_end']}",
        f"주차 표기: {saved.get('week_label', '-')}",
        f"보관: {user} · {now_kst().strftime(TIME_FMT)}",
    ]
    return BOM + "\n".join([*head, "", "-" * 40, "", str(saved.get("text", "")), ""])


# ── 보관 기록 (weekly_report body_json의 "archive") ─────────


def _archive_of(saved: dict[str, Any]) -> dict[str, Any]:
    a: dict[str, Any] = saved.get("archive") or {}
    a.setdefault("drafts", {})
    a.setdefault("report", None)
    a.setdefault("confirmed", False)
    return a


def _write(run_id: int, update: dict[str, Any]) -> None:
    """보관 기록만 바꿔 다시 저장한다.

    그사이 바뀐 보고서 내용을 덮지 않게 저장 직전에 다시 읽는다.
    """
    saved = repo.get_report(run_id) or {}
    a = _archive_of(saved)
    a["drafts"].update(update.get("drafts", {}))
    if "report" in update:
        a["report"] = update["report"]
    if "confirmed" in update:
        a["confirmed"] = update["confirmed"]
    saved["archive"] = a
    status = ReportStatus.confirmed if a["confirmed"] else ReportStatus.draft
    repo.save_report(run_id, saved, status=status.value)


def _record_failure(d: MailDraft, message: str) -> None:
    saved = repo.get_report(d.run_id) or {}
    old = _archive_of(saved)["drafts"].get(str(d.id)) or {}
    rec = ArchiveRecord(**{**old, "error": message})
    _write(d.run_id, {"drafts": {str(d.id): rec.model_dump()}})


def state(run_id: int) -> ArchiveState:
    saved = repo.get_report(run_id) or {}
    a = _archive_of(saved)
    return ArchiveState(
        folder_set=bool(get_settings().drive_reports_folder_id),
        folder_name=folder_name(saved) if "period_start" in saved else None,
        report_confirmed=bool(a["confirmed"]),
        report=ArchiveRecord(**a["report"]) if a["report"] else None,
        drafts={k: ArchiveRecord(**v) for k, v in a["drafts"].items()},
    )


# ── 보관 ──────────────────────────────────────────────


def _upload(folder_id: str, name: str, text: str) -> drive.DriveFile:
    return drive.upload_file(folder_id, name, text, "text/plain", replace=True)


def archive_draft(d: MailDraft, user: str) -> ArchiveRecord:
    """초안 하나를 드라이브에 보관한다. 담당자용이면 보고서도 함께 올리고 '확정'으로 표시한다."""
    if is_dropped(d):
        raise ArchiveRejected(DROPPED)
    if d.status not in (MailStatus.approved, MailStatus.sent):
        raise ArchiveRejected(NOT_APPROVED)
    saved = repo.get_report(d.run_id) or {}
    if "period_start" not in saved:
        raise ArchiveRejected(NO_REPORT)
    root = get_settings().drive_reports_folder_id
    try:
        if not root:
            raise ArchiveNotReady(NO_FOLDER)
        try:
            folder = drive.ensure_folder(root, folder_name(saved))
            f = _upload(folder, file_name(d), mail_text(d, saved, user))
            rf = None
            if d.kind == MailKind.staff_summary:
                rf = _upload(folder, str(_cfg()["report_file"]), report_text(saved, user))
        except GoogleAuthError as e:
            raise ArchiveNotReady(f"{NO_LOGIN} (사유: {e})") from e
        except drive.DriveError as e:
            raise ArchiveFailed(str(e)) from e
        except Exception as e:  # 연결 끊김·시간 초과 등: 발송 뒤 보관이라 500으로 끝나면 안 된다
            raise ArchiveFailed(
                f"드라이브 연결 실패({type(e).__name__}). 잠시 뒤 다시 보관해 주세요."
            ) from e
    except (ArchiveNotReady, ArchiveFailed) as e:
        _record_failure(d, str(e))
        raise
    at = now_kst().strftime(TIME_FMT)
    rec = ArchiveRecord(name=f.name, link=f.web_view_link, archived_at=at, archived_by=user)
    update: dict[str, Any] = {"drafts": {str(d.id): rec.model_dump()}}
    if rf is not None:
        update["report"] = ArchiveRecord(
            name=rf.name, link=rf.web_view_link, archived_at=at, archived_by=user
        ).model_dump()
        update["confirmed"] = True
    _write(d.run_id, update)
    return rec
