"""보고서 자동 생성 (KHS, 12-10 사용자 요청). 설계: docs/handover/auto_report_design.md.

[메일 한 번에 만들기] = 기존 기능을 순서대로 부른다. 새 판단 규칙은 없다.
  ① 자료 수집·선별·고객사 매칭·법령 (b1 자동 수집·분석과 같은 순서: collect/auto.run_once)
  ② 검토 필요 확인 (b1 결과를 읽을 수 있는지. 남아 있으면 여기서 멈춘다)
  ③ 법령 재안내 (이번 주 새 개정이 없고 재안내 글이 비어 있을 때만, reannounce_pick:
     b1 재안내 후보 중 곧 시행만 자동. 이미 시행 등은 [재안내 법령 고르기]에서 담당자가 고른다)
  ④ 오늘의 팁 (저장된 팁이 없을 때만, tip_pick)
  ⑤ 보고서 조립 (b2 report/service.build)
  ⑥ 메일 초안 (b2 draft/service.generate)
담당자가 고친 값(final_*, 고친 메일 본문, 저장한 재안내·팁)은 덮어쓰지 않는다 (AGENTS.md 0-5).

[Gmail 임시보관함에 넣기] = 초안을 승인(로그인 사용자)하고 Gmail 초안함에 저장한다.
다른 고객사 이름이 든 초안만 건너뛴다. 발송은 하지 않는다 (AGENTS.md 0-7).
넣은 고객사 메일 기준으로 누가 어느 법령을 받았는지 Supabase 비공개 표 law_sent에 적는다(12-11).

뒤에서 도는 작업이라 진행 상태는 메모리 + data/auto_report.json에 둔다 (DB 표를 만들지 않는다).
"""

import logging
import threading
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.auto_report import ai_polish, ai_review, reannounce_pick, tip_pick
from app.core.config import get_settings
from app.core.period import report_period
from app.core.storage import local_db

log = logging.getLogger(__name__)

CUTOFF = time(17, 0)  # 마감일 17시 기준 자료로 보고서를 쓴다
StepState = Literal["wait", "running", "done", "skipped", "failed"]
STEPS: list[tuple[str, str]] = [
    ("collect", "자료 수집·선별·고객사 매칭·법령"),
    ("ai_review", "AI가 검토 필요 정하기"),
    ("review", "검토 필요 확인"),
    ("reannounce", "법령 재안내"),
    ("tip", "오늘의 팁"),
    ("report", "보고서 조립"),
    ("drafts", "메일 초안"),
    ("polish", "AI가 경고 정리하기"),
    ("approve", "승인하기"),
]


class Step(BaseModel):
    id: str
    name: str
    state: StepState = "wait"
    message: str = ""


class Job(BaseModel):
    run_id: int | None = None
    week_label: str = ""
    state: Literal["idle", "running", "done", "failed", "needs_review"] = "idle"
    started_at: datetime | None = None
    finished_at: datetime | None = None
    started_by: str | None = None
    message: str = ""
    steps: list[Step] = Field(default_factory=list)
    # 화면 라벨용: 재안내를 이번에 자동으로 골랐는지, 고른 이유, 팁 주제
    reannounce_auto: bool = False
    reannounce_by_ai: bool = False
    reannounce_reason: str = ""
    tip_auto: bool = False
    tip_title: str = ""


class Status(BaseModel):
    job: Job
    run_id: int | None  # 오늘 일할 주차 (없으면 None)
    week_label: str
    deadline: date
    before_cutoff: bool  # 마감일 17시 전이면 True → 화면 안내 "17시 이후 글은 빠져요"
    closed: bool  # 마감한 주면 버튼을 잠근다


class GmailResult(BaseModel):
    draft_id: int
    subject: str
    result: Literal["saved", "skipped", "failed"]
    message: str = ""
    warnings: list[str] = []  # 넣을 때 확인한 것으로 본 경고 (화면에 그대로 보여 준다)


class GmailOut(BaseModel):
    saved: int
    skipped: int
    failed: int
    items: list[GmailResult]
    law_log: str = ""  # 누가 어느 법령을 받았는지 Supabase 기록 결과 (12-11)


class Busy(Exception):
    pass


class Closed(Exception):
    pass


_lock = threading.Lock()
_job: Job | None = None


def _file() -> Path:
    return get_settings().data_dir / "auto_report.json"


def load_job() -> Job:
    global _job
    if _job is not None:
        return _job
    p = _file()
    try:
        job = Job.model_validate_json(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        job = Job()
    if job.state == "running":  # 서버가 꺼지며 멈춘 작업
        job.state, job.message = "failed", "서버가 다시 켜져 작업이 멈췄어요. 다시 눌러 주세요."
    _job = job
    return job


def _save(job: Job) -> None:
    global _job
    _job = job
    p = _file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(job.model_dump_json(indent=1), encoding="utf-8")


class NoRun(Exception):
    pass


def _week_day(run: local_db.RunRow) -> date:
    """그 주차 안의 평일 하루 (표기 끝날 = 마감일). 옛 실행(일요일 끝)도 같은 주를 가리킨다."""
    return date.fromisoformat(run.shown_end or run.period_end)


def status(now: datetime | None = None, run_id: int | None = None) -> Status:
    """run_id를 주면 화면 맨 위 '보고 주차'에서 고른 주차 (12/12 HS), 안 주면 오늘 날짜의 주차."""
    now = now or local_db.now_kst()
    if run_id is not None:
        run = local_db.get_run(run_id)
        if run is None:
            raise NoRun("고른 보고 주차를 찾을 수 없어요. 주차를 다시 골라 주세요.")
        period = report_period(_week_day(run))
    else:
        period = report_period(now.date())
        run = local_db.run_for_week(period.period_end)
    job = load_job()
    if run is not None and job.run_id not in (None, run.id):
        job = Job()  # 지난 주차 작업은 보여 주지 않는다
    return Status(
        job=job,
        run_id=run.id if run else None,
        week_label=run.week_label if run else period.week_label,
        deadline=period.period_end,
        before_cutoff=now < datetime.combine(period.period_end, CUTOFF, tzinfo=now.tzinfo),
        closed=bool(run and run.closed_at),
    )


def _set(job: Job, sid: str, state: StepState, message: str = "") -> None:
    for s in job.steps:
        if s.id == sid:
            s.state, s.message = state, message
    _save(job)


def start(
    user: str,
    token: str | None,
    now: datetime | None = None,
    mail_only: bool = False,
    run_id: int | None = None,
) -> Job:
    """작업을 뒤에서 시작한다. 이미 도는 중이면 Busy, 마감한 주면 Closed.

    mail_only: [메일 다시 만들기] (12/11) — 자료 수집은 건너뛰고 지금 자료(담당자가 고친 값 포함)로
    AI 판단 → 재안내 → 팁 → 보고서 조립 → 메일 → 정리 → 승인을 다시 한다.
    """
    now = now or local_db.now_kst()
    st = status(now, run_id)
    if st.closed:
        raise Closed("마감한 주차예요. 마감을 풀어야 다시 만들 수 있어요.")
    if not _lock.acquire(blocking=False):
        raise Busy("이미 만드는 중이에요. 끝날 때까지 기다려 주세요.")
    job = Job(
        state="running",
        started_at=now,
        started_by=user,
        steps=[Step(id=i, name=n) for i, n in STEPS],
        week_label=st.week_label,
        run_id=st.run_id,
    )
    _save(job)

    def work() -> None:
        try:
            run_steps(job, token, now, mail_only)
        except Exception as e:  # noqa: BLE001 - 어느 단계에서 왜 멈췄는지 화면에 남긴다
            log.warning("보고서 자동 생성 실패: %s", e)
            job.state = "failed"
            job.message = str(getattr(e, "detail", "") or e)
            for s in job.steps:
                if s.state == "running":
                    s.state, s.message = "failed", job.message
        finally:
            job.finished_at = local_db.now_kst()
            _save(job)
            _lock.release()

    threading.Thread(target=work, name="auto-report", daemon=True).start()
    return job


def run_steps(job: Job, token: str | None, now: datetime, mail_only: bool = False) -> None:
    """실제 순서 (테스트는 이 함수를 바로 부른다)."""
    # 순서상 불러오기를 늦춘다: b1·b2 모듈이 core를 불러와서 서로 불러오는 고리를 피한다
    from app.b1_select.collect import auto as b1_auto
    from app.b2_mail.draft import service as draft_service
    from app.b2_mail.input import B1Unavailable, load_law_customers, load_selection
    from app.b2_mail.report import section2_law
    from app.b2_mail.report import service as report_service
    from app.b2_mail.tips.writer import ai_draft, has_placeholder
    from app.core.storage import repo

    if mail_only:
        if job.run_id is None:
            raise RuntimeError("이번 주 실행이 없어요. [메일 한 번에 만들기]를 먼저 눌러 주세요.")
        run_id = job.run_id
        _set(job, "collect", "skipped", "지금 자료 그대로 (담당자가 고친 값 포함)")
    else:
        # ① 수집·분석 (b1 자동 수집과 같은 자물쇠: 두 번 겹쳐 돌지 않게)
        _set(job, "collect", "running")
        # 화면에서 고른 주차가 오늘 주차가 아니면 (12/12 HS) 그 주 마감일 기준으로 수집한다.
        # b1 매일 자동 수집 기록(오늘 했는지)은 그대로 둔다: 지난 주차 수집이 오늘 기록을 덮지 않게.
        picked = local_db.get_run(job.run_id) if job.run_id is not None else None
        today_run = local_db.run_for_week(report_period(now.date()).period_end)
        past = picked is not None and (today_run is None or today_run.id != picked.id)
        when = datetime.combine(_week_day(picked), time(12, 0), tzinfo=now.tzinfo) if past else now
        if not b1_auto._lock.acquire(blocking=False):  # noqa: SLF001 - b1 자동 수집과 같은 자물쇠
            raise RuntimeError(b1_auto.BUSY)
        kept = b1_auto.load_state() if past else None
        try:
            got = b1_auto.run_once(when)
        finally:
            if kept is not None:
                b1_auto._save_state(kept)  # noqa: SLF001
            b1_auto._lock.release()  # noqa: SLF001
        if not got.ok or got.run_id is None:
            raise RuntimeError(got.message or "자료 수집·분석에 실패했어요")
        run_id = got.run_id
        job.run_id, job.week_label = run_id, got.week_label
        n_fail = len(got.failed_sources)
        fails = f" · 실패 출처 {n_fail}곳(수동 업로드 필요)" if n_fail else ""
        _set(
            job,
            "collect",
            "done",
            f"원문 {got.total}건 · 관련 {got.relevant} · 검토 필요 {got.review_needed}{fails}",
        )

    # ①-2 남은 '검토 필요'(△ 고객사 후보 포함)를 사람 대신 AI가 정한다 (ai_* 칸만, 12-10)
    _set(job, "ai_review", "running")
    r = ai_review.review(run_id)
    # 자동 생성 탭은 '검토 필요'에서 멈추지 않는다 (12-13 HS)
    # AI가 못 정한 것은 관련으로 두고 넘어간다 (누락 방지)
    fb = ai_review.fallback(run_id)
    msg = " · ".join(x for x in (r.message, fb.message) if x)
    _set(job, "ai_review", "done", msg)

    # ② 검토 필요가 남았으면 b1 결과를 읽을 수 없다(409) → 여기서 멈춘다
    _set(job, "review", "running")
    try:
        ws = load_selection(run_id, token)
    except B1Unavailable as e:
        if e.status_code == 409:
            job.state = "needs_review"
            job.message = str(e)
            _set(job, "review", "failed", str(e))
            return
        raise
    _set(job, "review", "done", "검토 필요 항목 없음")

    # ③ 법령 재안내: 이번 주 메일로 가는 새 개정이 없고, 저장된 재안내 글도 없을 때만
    _set(job, "reannounce", "running")
    saved = repo.get_report(run_id) or {}
    new = section2_law.order_new(ws.law_changes)
    # 12/12 팀원 요청: 관련 고객사가 0곳인 새 법령은 담당자용 요약에만 가고 고객사 메일엔 안 간다
    # → 그런 법령만 있으면 고객사 메일 법령 칸이 비므로 재안내를 건너뛰지 않는다.
    try:
        who = load_law_customers(run_id, token)
    except B1Unavailable:
        who = None
    if who is not None:
        new = [c for c in new if who.get(c.id)]
    if new:
        _set(job, "reannounce", "skipped", f"이번 주 새 개정 {len(new)}건이 있어 재안내 안 함")
    elif saved.get("reannounce") and saved.get("reannounce") != saved.get(reannounce_pick.TEXT):
        _set(job, "reannounce", "skipped", "담당자가 메일 탭에 저장한 재안내 글을 그대로 씀")
    else:
        # 고른 주차가 지난 주면 그 주 마감일 기준으로 재안내 후보를 고른다 (12/12 HS)
        run_row = local_db.get_run(run_id)
        day = now.date()
        if run_row is not None and _week_day(run_row) < report_period(now.date()).period_start:
            day = _week_day(run_row)
        msg, by_ai = make_reannounce(run_id, day.isoformat())
        if by_ai is None:
            _set(job, "reannounce", "skipped", msg)
        else:
            job.reannounce_auto, job.reannounce_by_ai, job.reannounce_reason = True, by_ai, msg
            _set(job, "reannounce", "done", msg)

    # ④ 오늘의 팁: 저장된 팁이 없을 때만
    _set(job, "tip", "running")
    if saved.get("tip"):
        _set(job, "tip", "skipped", "담당자가 저장한 팁을 그대로 씀")
    else:
        topic = tip_pick.pick(run_id)
        draft = ai_draft(topic) if topic else None
        if topic is None or draft is None:
            _set(job, "tip", "skipped", "고를 팁 주제가 없어요")
        elif has_placeholder(draft.text):
            _set(
                job,
                "tip",
                "skipped",
                "AI를 쓰지 못해 팁을 비워 뒀어요 (보고서·메일 탭에서 직접 넣기)",
            )
        else:
            report_service.set_tip(run_id, draft.text, topic.id)
            job.tip_auto, job.tip_title = True, topic.title
            _set(job, "tip", "done", f"무작위로 고름: {topic.title}")

    # ⑤ 보고서 조립 → ⑥ 메일 초안 (기존 버튼과 같은 함수)
    # 12/11 HS: 결과는 보고서·메일 탭 [메일 만들기]와 똑같아야 한다 → 내용 없는 섹션은 뺀다.
    # 예전(12/10)에 이 탭이 켜 둔 "빈 섹션도 '해당 없음'으로 남기기"는 지운다.
    _set(job, "report", "running")
    body = repo.get_report(run_id) or {}
    if "keep_empty_sections" in body:
        body.pop("keep_empty_sections")
        repo.save_report(run_id, body)
    report_service.build(run_id, token)
    _set(job, "report", "done")
    _set(job, "drafts", "running")
    drafts = draft_service.generate(run_id, token)
    _set(job, "drafts", "done", f"{len(drafts)}통")
    # 12/10 HS: 사람 확인 없이 바로 보낼 수 있게 '확인 필요'·원문에 없는 숫자 경고를 AI가 정리
    _set(job, "polish", "running")
    try:
        pol = ai_polish.polish(run_id, token)
        _set(job, "polish", "done", pol.message)
    except Exception as e:  # noqa: BLE001 — 정리만 실패한 것이라 초안은 그대로 쓴다
        _set(job, "polish", "failed", f"경고 정리 실패: {e}")
    # 12/11 HS: 이 탭은 버튼 두 개(만들기·Gmail)만 누른다 → 만든 메일은 누른 사람 이름으로 승인까지
    _set(job, "approve", "running")
    ok, skipped = approve_all(run_id, job.started_by or "auto-report")
    note = f" · 다른 고객사 이름이 들어 있어 {skipped}통은 승인 안 함" if skipped else ""
    _set(job, "approve", "done", f"{ok}통 승인 ({job.started_by or '자동'}){note}")
    job.state = "done"
    job.message = f"메일 초안 {len(drafts)}통을 만들었어요"


def reannounce_texts(run_id: int, rows: list[dict[str, Any]]) -> list[str]:
    """고른 후보 → 재안내 칸 글 (보고서·메일 탭 [재안내] 고르기와 같은 모양, b2 section2_law).

    rows는 b1 재안내 후보(law/announced.candidates) 한 줄씩. 글 제목에 「법령명」이 들어가고,
    b1이 그 이름으로 재안내 법령을 찾아 **받는 고객사**를 정한다(12-11, law/customers.for_mail:
    예전에 받은 고객사 → 없으면 지금 관련 고객사 → 둘 다 없으면 담당자용 요약에만).
    그 안에서 고객사마다 AI가 고른 결과(reannounce_pick.assign)로 b2가 한 번 더 거른다.
    이 회차 법령 목록에 있는 것은 b1 [재안내 허용]도 켠다.
    """
    from app.b1_select.law import reannounce as b1_reannounce
    from app.b2_mail.report import section2_law
    from app.core.storage import repo

    here = {x.id for x in repo.list_law(run_id)}
    for x in rows:
        if x.get("law_id") in here:
            b1_reannounce.set_allowed(run_id, str(x["law_id"]), True)
    return [section2_law.reannounce_option(x).text for x in rows]


def make_reannounce(run_id: int, today: str) -> tuple[str, bool | None]:
    """재안내 후보 전부를 고객사마다 AI가 골라 글을 만들고, 화주별 결과를 저장한다 (12/11 HS).

    글(담당자용 요약)에는 한 고객사라도 받는 법령이 모두 들어간다.
    돌려주는 값: (화면 문구, AI를 썼는지). 넣을 법령이 없으면 (이유, None)이고 글을 비운다.
    """
    from app.b2_mail.report import service as report_service

    rows = reannounce_pick.pool(run_id)
    got = reannounce_pick.assign(run_id, rows, today) if rows else None
    if got is None or not got.rows:
        report_service.set_reannounce(run_id, None)
        _save_auto(run_id, None, {})
        return "다시 안내할 법령 후보가 없어요", None
    text = "\n\n".join(reannounce_texts(run_id, got.rows)) or None
    report_service.set_reannounce(run_id, text)
    _save_auto(run_id, text, got.keep)
    names = ", ".join(str(r.get("title") or r.get("law_name")) for r in got.rows)
    return f"{names} · {got.reason}", got.by_ai


def _save_auto(run_id: int, text: str | None, keep: dict[str, list[str]]) -> None:
    from app.core.storage import repo

    saved = repo.get_report(run_id) or {}
    saved[reannounce_pick.TEXT] = text
    saved[reannounce_pick.KEEP] = keep
    repo.save_report(run_id, saved)


class ReannounceRow(BaseModel):
    """자동 생성 화면 [AI가 고른 재안내] 한 줄 (b1 후보 + 화주별 AI 결과). 고르기는 없다."""

    law_id: str
    title: str
    effective_at: str | None = None
    when: str  # 곧 시행 · 이미 시행
    last_announced: str  # 마지막으로 안내한 주차
    customers: list[str]  # AI가 이 법령을 넣은 고객사(가명 ID)
    included: (
        bool  # 재안내 글(담당자용 요약)에 들어감. 고객사가 비어도 담당자용 요약에는 들어갈 수 있다
    )


class ReannounceView(BaseModel):
    run_id: int
    items: list[ReannounceRow]
    has_new_law: bool  # 이번 주 새 개정이 있으면 재안내는 쓰지 않는다
    staff_text: bool  # 보고서·메일 탭에서 담당자가 쓴 재안내 글을 쓰는 중 (AI 결과 대신)


def _current_run(run_id: int) -> local_db.RunRow:
    run = local_db.get_run(run_id)
    if run is None:
        raise LookupError("주간 실행을 찾을 수 없어요")
    return run


def reannounce_view(run_id: int) -> ReannounceView:
    """b1 후보 + 고객사마다 AI가 넣은 결과 (읽기만)."""
    from app.b1_select.law import notices
    from app.b1_select.result import in_period
    from app.core.storage import repo

    run = _current_run(run_id)
    saved = repo.get_report(run_id) or {}
    new = any(in_period(x, run.period_start, run.period_end) for x in notices.live_laws(run_id))
    keep = saved.get(reannounce_pick.KEEP) or {}
    text = saved.get("reannounce")
    ours = not text or text == saved.get(reannounce_pick.TEXT)
    items = [
        ReannounceRow(
            law_id=str(r["law_id"]),
            title=str(r.get("title") or r.get("law_name") or "확인 필요"),
            effective_at=r.get("effective_at"),
            when=str(r.get("when", "")),
            last_announced=str(r.get("last_announced", "")),
            customers=list(keep.get(reannounce_pick.law_key(r.get("law_name")), []))
            if ours
            else [],
            included=ours and reannounce_pick.law_key(r.get("law_name")) in keep,
        )
        for r in reannounce_pick.candidates(run_id)
    ]
    return ReannounceView(run_id=run_id, items=items, has_new_law=new, staff_text=not ours)


def redo_reannounce(run_id: int, today: str) -> ReannounceView:
    """[AI가 다시 고르기]: 보고서·메일 탭에서 쓴 재안내 글 대신 AI 결과로 다시 만든다.

    메일 반영은 [메일 다시 만들기]. 이 회차 목록에 있는 법령의 b1 [재안내 허용]은 AI 결과에 맞춘다.
    """
    from app.b1_select.law import reannounce as b1_reannounce
    from app.core.storage import repo

    run = _current_run(run_id)
    if run.closed_at:
        raise Closed("마감한 주차예요")
    here = {x.id for x in repo.list_law(run_id)}
    for r in reannounce_pick.candidates(run_id):
        if r["law_id"] in here:
            b1_reannounce.set_allowed(run_id, str(r["law_id"]), False)
    make_reannounce(run_id, today)
    return reannounce_view(run_id)


def approve_all(run_id: int, user: str) -> tuple[int, int]:
    """이 주 메일 초안을 모두 승인한다 (보낸 것·대상에서 빠진 것 제외). 발송은 하지 않는다.

    12/11 HS: 보고서 자동 생성 탭은 AI가 판단·정리까지 하고 승인까지 끝낸다. 승인자는 버튼을 누른
    로그인 사용자(AGENTS.md 0-6-1). 남은 경고는 확인한 것으로 본다(to_gmail과 같다).
    다른 고객사 이름이 든 고객사 메일만 승인하지 않는다 (AGENTS.md 0-3).
    돌려주는 값: (승인한 수, 다른 고객사 이름 때문에 건너뛴 수).
    """
    from app.b2_mail.draft.checks import OTHER_CUSTOMER
    from app.b2_mail.draft.customer import is_dropped
    from app.b2_mail.send import approve
    from app.core.schema import MailStatus
    from app.core.storage import repo

    ok = skipped = 0
    for d in repo.list_drafts(run_id):
        if is_dropped(d) or d.status != MailStatus.draft:
            continue
        if any(w.startswith(OTHER_CUSTOMER) for w in d.warnings):
            skipped += 1
            continue
        try:
            approve.approve(d, user, acknowledge_warnings=True)
            ok += 1
        except approve.ApproveError:
            skipped += 1
    return ok, skipped


def to_gmail(run_id: int, user: str, token: str | None = None) -> GmailOut:
    """초안을 승인하고 Gmail 초안함에 넣는다. 발송하지 않는다.

    12/10 HS: 자동 탭은 사람 확인 없이 임시보관함까지 가야 한다 → '확인 필요'·원문에 없는 숫자 같은
    경고는 승인 때 확인한 것으로 보고 넣는다.
    경고는 결과에 그대로 보여 주고, 발송은 Gmail에서 사람이 한다.
    다른 고객사 이름이 든 고객사 메일은 이름이 새는 일이라 넣지 않는다 (AGENTS.md 0-3).
    """
    from app.b2_mail.draft.checks import OTHER_CUSTOMER
    from app.b2_mail.draft.customer import is_dropped
    from app.b2_mail.send import approve, gmail_draft
    from app.core.schema import MailKind, MailStatus
    from app.core.storage import repo

    run = local_db.get_run(run_id)
    if run is None:
        raise LookupError("주간 실행을 찾을 수 없어요")
    if run.closed_at:
        raise Closed("마감한 주차예요")
    items: list[GmailResult] = []
    names: dict[str, str] | None = None  # 고객사 메일 제목에 붙일 화주 이름 (한 번만 읽음)
    for d in repo.list_drafts(run_id):
        if is_dropped(d):
            continue  # 이번 주 안내 대상에서 빠진 고객사 초안은 목록에도 안 보인다
        r = GmailResult(draft_id=d.id, subject=d.subject, result="skipped")
        if d.status == MailStatus.sent:
            r.message = "이미 보낸 메일"
        elif d.status == MailStatus.draft and any(w.startswith(OTHER_CUSTOMER) for w in d.warnings):
            r.message = "다른 고객사 이름이 들어 있어 넣지 않음 (보고서·메일 탭에서 고친 뒤 승인)"
        else:
            r.warnings = list(d.warnings) if d.status == MailStatus.draft else []
            try:
                if d.status == MailStatus.draft:
                    approve.approve(d, user, acknowledge_warnings=True)
                    d = repo.get_draft(d.id) or d
                if d.kind == MailKind.customer and names is None:
                    names = gmail_draft.customer_names(token)
                gid = gmail_draft.save_to_gmail(d, names=names)
                repo.update_draft(d.id, gmail_draft_id=gid)
                r.result = "saved"
                r.message = (
                    f"임시보관함에 넣음 · 경고 {len(r.warnings)}개 (Gmail에서 확인 후 보내 주세요)"
                    if r.warnings
                    else "임시보관함에 넣음"
                )
            except gmail_draft.GmailNotReady as e:
                r.result, r.message = "failed", str(e)
                items.append(r)
                break  # 구글 연결이 안 되면 나머지도 안 된다
            except (approve.ApproveError, gmail_draft.GmailFailed, gmail_draft.GmailLocked) as e:
                r.result, r.message = "failed", str(e)
        items.append(r)
    return GmailOut(
        law_log=_log_law_sent(run, items),
        saved=sum(1 for i in items if i.result == "saved"),
        skipped=sum(1 for i in items if i.result == "skipped"),
        failed=sum(1 for i in items if i.result == "failed"),
        items=items,
    )


def _log_law_sent(run: local_db.RunRow, items: list[GmailResult]) -> str:
    """임시보관함에 넣은 고객사 메일로 누가 어느 법령을 받았는지 Supabase에 적는다 (12-11 HS).

    받는 고객사는 b1 law/customers.for_mail 값(새 법령: 관련 고객사, 재안내: 받은 곳 → 관련).
    실패해도 메일 작업 결과는 그대로 돌려준다.
    """
    from app.b1_select.law import announced, notices
    from app.b1_select.law import customers as law_customers
    from app.b1_select.result import in_period
    from app.core.schema import MailKind
    from app.core.storage import law_sent, repo

    saved = {i.draft_id for i in items if i.result == "saved"}
    got = {
        d.customer_id
        for d in repo.list_drafts(run.id)
        if d.id in saved and d.kind == MailKind.customer and d.customer_id
    }
    if not got:
        return ""
    try:
        laws: dict[str, tuple[str | None, date | None, str]] = {}
        for x in notices.live_laws(run.id):
            if in_period(x, run.period_start, run.period_end):
                laws[x.id] = (x.law_name, x.effective_at, "new")
        for x in announced.mail_laws(run.id):
            laws.setdefault(x.id, (x.law_name, x.effective_at, "reannounce"))
        rows = law_sent.rows_for(run.id, run.week_label, laws, law_customers.for_mail(run.id), got)
    except Exception as e:  # noqa: BLE001 - 기록 준비 실패가 메일 작업을 막지 않게
        log.warning("law_sent 준비 실패: %s", e)
        return f"받은 법령 기록 실패: {type(e).__name__}"
    return law_sent.record(rows)
