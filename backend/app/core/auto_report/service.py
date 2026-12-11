"""보고서 자동 생성 (KHS, 12-10 사용자 요청). 설계: docs/handover/auto_report_design.md.

[메일 한 번에 만들기] = 기존 기능을 순서대로 부른다. 새 판단 규칙은 없다.
  ① 자료 수집·선별·고객사 매칭·법령 (b1 자동 수집·분석과 같은 순서: collect/auto.run_once)
  ② 검토 필요 확인 (b1 결과를 읽을 수 있는지. 남아 있으면 여기서 멈춘다)
  ③ 법령 재안내 (이번 주 새 개정이 없고 재안내 글이 비어 있을 때만, reannounce_pick)
  ④ 오늘의 팁 (저장된 팁이 없을 때만, tip_pick)
  ⑤ 보고서 조립 (b2 report/service.build)
  ⑥ 메일 초안 (b2 draft/service.generate)
담당자가 고친 값(final_*, 고친 메일 본문, 저장한 재안내·팁)은 덮어쓰지 않는다 (AGENTS.md 0-5).

[Gmail 임시보관함에 넣기] = 경고 없는 초안을 승인(로그인 사용자)하고 Gmail 초안함에 저장한다.
경고가 있는 초안은 건너뛴다. 발송은 하지 않는다 (AGENTS.md 0-7).

뒤에서 도는 작업이라 진행 상태는 메모리 + data/auto_report.json에 둔다 (DB 표를 만들지 않는다).
"""

import logging
import threading
from datetime import date, datetime, time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.core.auto_report import ai_polish, ai_review, reannounce_pick, tip_pick
from app.core.config import get_settings
from app.core.period import report_period
from app.core.schema import LawChange
from app.core.storage import local_db

log = logging.getLogger(__name__)

KEEP_ALL = ["inspection", "law", "tip"]  # 빈 섹션도 "해당 없음"으로 남길 섹션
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


def status(now: datetime | None = None) -> Status:
    now = now or local_db.now_kst()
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


def start(user: str, token: str | None, now: datetime | None = None) -> Job:
    """작업을 뒤에서 시작한다. 이미 도는 중이면 Busy, 마감한 주면 Closed."""
    now = now or local_db.now_kst()
    st = status(now)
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
            run_steps(job, token, now)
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


def run_steps(job: Job, token: str | None, now: datetime) -> None:
    """실제 순서 (테스트는 이 함수를 바로 부른다)."""
    # 순서상 불러오기를 늦춘다: b1·b2 모듈이 core를 불러와서 서로 불러오는 고리를 피한다
    from app.b1_select.collect import auto as b1_auto
    from app.b1_select.law import reannounce as b1_reannounce
    from app.b2_mail.draft import service as draft_service
    from app.b2_mail.input import B1Unavailable, load_selection
    from app.b2_mail.report import section2_law
    from app.b2_mail.report import service as report_service
    from app.b2_mail.tips.writer import ai_draft, has_placeholder
    from app.core.storage import repo

    # ① 수집·분석 (b1 자동 수집과 같은 자물쇠: 두 번 겹쳐 돌지 않게)
    _set(job, "collect", "running")
    if not b1_auto._lock.acquire(blocking=False):  # noqa: SLF001 - b1 자동 수집과 같은 자물쇠
        raise RuntimeError(b1_auto.BUSY)
    try:
        got = b1_auto.run_once(now)
    finally:
        b1_auto._lock.release()  # noqa: SLF001
    if not got.ok or got.run_id is None:
        raise RuntimeError(got.message or "자료 수집·분석에 실패했어요")
    run_id = got.run_id
    job.run_id, job.week_label = run_id, got.week_label
    fails = (
        f" · 실패 출처 {len(got.failed_sources)}곳(수동 업로드 필요)" if got.failed_sources else ""
    )
    _set(
        job,
        "collect",
        "done",
        f"원문 {got.total}건 · 관련 {got.relevant} · 검토 필요 {got.review_needed}{fails}",
    )

    # ①-2 남은 '검토 필요'(△ 고객사 후보 포함)를 사람 대신 AI가 정한다 (ai_* 칸만, 12-10)
    _set(job, "ai_review", "running")
    r = ai_review.review(run_id)
    _set(job, "ai_review", "done" if r.decided or not r.failed else "failed", r.message)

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
    if new:
        _set(job, "reannounce", "skipped", f"이번 주 새 개정 {len(new)}건이 있어 재안내 안 함")
    elif saved.get("reannounce"):
        _set(job, "reannounce", "skipped", "담당자가 저장한 재안내 글을 그대로 씀")
    else:
        p = reannounce_pick.pick(run_id, now.date())
        if not p.law_ids:
            msg = p.reason + (f" (다시 찾기 실패: {'; '.join(p.notes[:2])})" if p.notes else "")
            _set(job, "reannounce", "skipped", msg)
        else:
            texts = reannounce_texts(run_id, p.laws)
            report_service.set_reannounce(run_id, "\n\n".join(texts) or None)
            job.reannounce_auto, job.reannounce_by_ai = True, p.by_ai
            job.reannounce_reason = p.reason
            names = ", ".join(b1_reannounce.title(x) for x in p.laws)
            _set(job, "reannounce", "done", f"{'AI가' if p.by_ai else '규칙으로'} 고름: {names}")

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
    # 섹션 4개(부적합·검사지시·법령·검역 정보)를 모두 넣는다: 내용이 없으면 "해당 없음" 문장 (12-10)
    _set(job, "report", "running")
    body = repo.get_report(run_id) or {}
    if body.get("keep_empty_sections") != KEEP_ALL:
        repo.save_report(run_id, {**body, "keep_empty_sections": KEEP_ALL})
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
    job.state = "done"
    job.message = f"메일 초안 {len(drafts)}통을 만들었어요"


def reannounce_texts(run_id: int, laws: list[LawChange]) -> list[str]:
    """고른 법령 → 재안내 칸 글 (보고서·메일 탭 [재안내] 고르기와 같은 모양, b2 section2_law).

    이 회차 법령 목록에 있는 것은 b1 [재안내 허용]으로 표시하고 b1이 준 칸 값(확인한 요지·대상 제품·
    조건)을 쓴다 → 고객사 메일도 법령 카드의 관련 화주로 거른다.
    목록에 없는 지난 개정은 b1 표에 쓰지 않고(LSH 담당) 원문 값으로 바로 글을 만든다.
    이때 관련 화주를 모르므로 고객사 메일에는 모두 들어간다(누락 방지, section2_law._keep).
    """
    from app.b1_select.law import reannounce as b1_reannounce
    from app.b1_select.law.summarize import tidy_excerpt
    from app.b2_mail.report import section2_law
    from app.core.storage import repo

    here = {x.id for x in repo.list_law(run_id)}
    for x in laws:
        if x.id in here:
            b1_reannounce.set_allowed(run_id, x.id, True)
    rows = {r.law_id: r.model_dump(mode="json") for r in b1_reannounce.items(run_id)}
    out: list[str] = []
    for x in laws:
        raw = rows.get(x.id) or {
            "law_id": x.id,
            "title": b1_reannounce.title(x),
            "law_name": x.law_name,
            "change_type": x.change_type,
            "number": x.number,
            "promulgated_at": x.promulgated_at.isoformat() if x.promulgated_at else None,
            "effective_at": x.effective_at.isoformat() if x.effective_at else None,
            "summary": (x.final_summary or "").strip() or None,
            "ai_summary": tidy_excerpt(x.ai_summary),
            "source_url": x.source_url,
            **b1_reannounce._target(x.id),  # noqa: SLF001 - 대상 제품·조건 (b1 기록, 없으면 확인 필요)
        }
        out.append(section2_law.reannounce_option(raw).text)
    return out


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
        saved=sum(1 for i in items if i.result == "saved"),
        skipped=sum(1 for i in items if i.result == "skipped"),
        failed=sum(1 for i in items if i.result == "failed"),
        items=items,
    )
