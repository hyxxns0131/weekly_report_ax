"""지난 안내 불러오기 (B2-01·07, 12/8 미팅 "지난 안내는 기간 제한 없이 언제든 다시 쓰기").

예전 주에 저장한 법령 재안내 글(`reannounce`)과 오늘의 팁 글(`tip`)을 목록으로 돌려준다.
- 기간 제한 없이 모든 주. 지금 보는 주는 뺀다.
- 같은 글을 여러 주에 썼으면 가장 최근 주 한 줄로 합치고 몇 주에 썼는지 센다.
- 보낸 날은 그 주 메일(담당자용 요약 먼저)을 '보냄'으로 표시한 날. 참고로만 보여 준다.
- 직접 쓴 안내도 [저장]만 하면 다음 주부터 여기에 들어간다(따로 저장 버튼 없음).
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.b2_mail.report.section1_unfit import unlink
from app.b2_mail.report.section2_law import LAW_NAME, law_heads
from app.core.period import friday_of
from app.core.schema import MailDraft
from app.core.storage import repo
from app.core.storage.local_db import list_runs

TITLE_MAX = 40


PastKind = Literal["law", "fixed", "other", "own", "upload"]


class PastText(BaseModel):
    run_id: int | None  # 이 글을 마지막으로 쓴 주의 실행 (과거 메일에서 넣은 팁은 None)
    week_label: str  # "2026년 12월 1주차"
    title: str  # 목록 이름 (법령명들 또는 팁 주제·첫 줄)
    text: str  # 글상자에 넣을 글 그대로
    # law = 법령 재안내 / 팁: fixed 고정(추가 포함) 주제 · other 지금은 없는 주제(예전 '이번 주
    # 자료' 주제·지운 추가 주제) · own 직접 쓴 글 · upload 올린 자료 AI 요약
    kind: PastKind
    topic_id: str | None = None  # 팁 주제 (직접 쓴 글이면 None)
    sent_on: str | None = None  # 그 주 메일을 보낸 날 "12/05" (안 보냈으면 None)
    weeks: int = 1  # 같은 글을 쓴 주 수
    written_on: date | None = None  # 쓴 날 (그 주 마감 금요일, 과거 메일은 발송일)
    # 아래는 '지난 팁 불러오기'(tips/past_list.py)가 채운다
    key: str = ""  # 화면 목록 키 ("run:12", "mail:3")
    group: str = ""  # 목록 묶음 이름 (분야 · '예전 주제' · '직접 쓴 글')
    from_mail: bool = False  # 과거 메일 10통에서 넣은 글
    mail_week: str | None = None  # 과거 메일 제목 주차 ("8월 1주차")
    older: bool = False  # 같은 주제의 더 최근 글이 있음 → "예전 글"
    basis_changed: bool = False  # 그 주제의 '기준 바뀐 날짜'보다 먼저 쓴 글 → 경고


def _first_line(text: str) -> str:
    line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    line = unlink(line).lstrip("#").strip()
    return line if len(line) <= TITLE_MAX else line[:TITLE_MAX] + "…"


def _law_title(text: str) -> str:
    names = [m.group(1) for h in law_heads(text) if (m := LAW_NAME.search(unlink(h)))]
    if not names:
        return _first_line(text)
    return f"「{names[0]}」" + (f" 외 {len(names) - 1}건" if len(names) > 1 else "")


def _sent_on(drafts: list[MailDraft]) -> str | None:
    sent = [d for d in drafts if d.sent_at is not None]
    if not sent:
        return None
    staff = [d for d in sent if d.kind.value == "staff_summary"]
    at = max(d.sent_at for d in (staff or sent) if d.sent_at is not None)
    return f"{at.month:02d}/{at.day:02d}"


UPLOAD_TOPIC = "upload"  # tips/upload.py와 같은 값 (AI활용 주간 검역 정보 만들기)


def _tip_kind(topic_id: str | None, fixed: dict[str, str]) -> PastKind:
    """'이번 주 자료에서' 주제(12/10 지움)나 지운 추가 주제로 쓴 글은 other (주제 칸만 빈다)."""
    if topic_id is None:
        return "own"
    if topic_id == UPLOAD_TOPIC:
        return "upload"
    return "fixed" if topic_id in fixed else "other"


def past_texts(
    field: Literal["reannounce", "tip"], run_id: int, fixed_titles: dict[str, str] | None = None
) -> list[PastText]:
    """지금 주(run_id)를 뺀 모든 주의 저장 글. 최신 주가 먼저."""
    fixed = fixed_titles or {}
    saved = repo.list_reports()
    runs = list_runs()  # 주마다 하나, 최신 주 먼저
    now = next((r for r in runs if r.id == run_id), None)
    this_week = friday_of(date.fromisoformat(now.period_end)) if now else None
    out: dict[str, PastText] = {}
    for run in runs:
        if run.id == run_id or friday_of(date.fromisoformat(run.period_end)) == this_week:
            continue
        body = saved.get(run.id) or {}
        text = (body.get(field) or "").strip()
        if not text:
            continue
        if text in out:
            out[text].weeks += 1
            continue
        if field == "reannounce":
            kind: PastKind = "law"
            topic_id, title = None, _law_title(text)
        else:
            topic_id = body.get("tip_topic")
            kind = _tip_kind(topic_id, fixed)
            title = fixed.get(topic_id or "") or _first_line(text)
        out[text] = PastText(
            run_id=run.id,
            week_label=run.week_label,
            title=title,
            text=text,
            kind=kind,
            topic_id=topic_id,
            sent_on=_sent_on(repo.list_drafts(run.id)),
            written_on=friday_of(date.fromisoformat(run.period_end)),
            key=f"run:{run.id}",
        )
    return list(out.values())
