"""B1-01~11 자동 수집·분석 (LSH, 12-10 사용자 요청).

마감일 전까지 하루 한 번, 화면의 [자동 수집·분석]과 같은 순서로 이번 주 자료를 미리 모은다.
그래야 담당자가 누르기 전에도 홈 화면에 "검토 필요 n건, 법령 n건"이 보인다.

언제 도나 (보고 기간·공휴일은 core/period.py 그대로)
- 오늘이 이번 주 수집 기간 안이고 마감일 "전날까지"일 때만 (보통 월~목).
  금요일이 공휴일이면 마감일이 목요일이라 월~수까지만.
- 마감일에는 돌지 않는다. 담당자가 직접 누른다(마감일 17시 기준 자료로 보고서를 쓰므로).
- 토·일은 막 끝난 주(마감일이 지난 주)라 돌지 않는다. 월요일 첫 수집이 지난 마감일 글
  (17시 뒤에 올라온 것)부터 다시 받는다(collect/service.fetch_window).
- 마감한 주는 돌지 않는다.
- 수집일마다 하루 한 번, 오전 9시에. 9시 전에는 돌지 않는다.
  9시에 PC·프로그램이 꺼져 있었으면 그날 켜진 뒤(또는 홈 화면을 연 뒤) 한 번 따라잡는다.
- 전체가 실패하면(예: 고객사 목록을 못 읽음) 1시간 뒤 다시, 하루 3번까지.
  출처 몇 곳만 실패한 것은 "했음"으로 본다(화면 출처 상태에 남고, 그 출처는 수동 업로드).

누가 부르나
- start(): 서버가 켜질 때 한 번 부르면 뒤쪽 일꾼(스레드)이 떠서 매일 오전 9시에 깨어 돌린다
  (켜질 때 이미 9시가 지났으면 1분 뒤 한 번 확인, 실패하면 1시간 뒤 다시).
  지금은 main.py에서 부르지 않는다(KHW 변경 요청 대기). 그전에는 아래 run_if_due를 홈 화면이 부른다.
- run_if_due(): 확인 한 번 (홈 화면이 열릴 때 불러도 된다. 할 일이 없으면 바로 끝난다).
- 결과는 data/b1_auto_collect.json에 남기고 status()로 읽는다(홈 화면 "자동 수집 12/9 09:02").
담당자가 고친 값(final_*)은 덮어쓰지 않는다(분석·고객사 판단의 기존 규칙, AGENTS.md 0-5).
"""

import logging
import os
import threading
from datetime import date, datetime, time, timedelta
from pathlib import Path

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.period import report_period
from app.core.storage import local_db

log = logging.getLogger(__name__)

AUTO_USER = "자동 수집"
RUN_AT = time(9, 0)  # 수집일마다 오전 9시
FIRST_CHECK_SEC = 60  # 서버가 켜지고 1분 뒤 첫 확인 (켜지는 동안 화면을 막지 않게)
RETRY_AFTER = timedelta(hours=1)
MAX_TRIES = 3  # 하루에 전체 실패를 다시 시도하는 횟수
ENV_SWITCH = "B1_AUTO_COLLECT"  # "off"면 자동 수집을 끈다 (기본 켬)

_lock = threading.Lock()  # 자동 수집과 담당자 수집이 겹치지 않게
_started = False


class AutoState(BaseModel):
    """마지막 자동 수집 기록 (data/b1_auto_collect.json)."""

    day: date | None = None  # 마지막으로 시도한 날
    at: datetime | None = None  # 마지막 자동 수집 시각 (시작)
    tries: int = 0  # 그날 시도 횟수
    ok: bool = False  # 그날 수집·분석을 마쳤는지
    run_id: int | None = None
    week_label: str = ""
    message: str = ""
    failed_sources: list[str] = Field(default_factory=list)
    total: int = 0  # 이번 주 원문 수
    relevant: int = 0
    review_needed: int = 0
    irrelevant: int = 0
    laws_added: int = 0  # 이번 수집에서 새로 들어온 법령 수


class AutoStatus(BaseModel):
    """홈 화면용: 마지막 자동 수집 + 오늘 자동 수집 차례인지."""

    enabled: bool
    running: bool
    last: AutoState
    due_today: bool
    reason: str  # 오늘 돌지 않는(또는 도는) 이유, 화면에 그대로 써도 되는 문장
    deadline: date  # 이번 주 마감일 (이날은 담당자가 직접)


def _file() -> Path:
    return get_settings().data_dir / "b1_auto_collect.json"


def load_state() -> AutoState:
    p = _file()
    if not p.exists():
        return AutoState()
    try:
        return AutoState.model_validate_json(p.read_text(encoding="utf-8"))
    except ValueError:
        return AutoState()


def _save_state(s: AutoState) -> None:
    p = _file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s.model_dump_json(indent=2), encoding="utf-8")


def enabled() -> bool:
    return os.environ.get(ENV_SWITCH, "").strip().lower() not in {"off", "false", "0"}


def running() -> bool:
    return _lock.locked()


BUSY = "자동 수집·분석이 도는 중이에요. 1~2분 뒤 다시 눌러 주세요."


def stop_if_running() -> None:
    """담당자가 수집·분석을 누를 때 자동 수집이 도는 중이면 409 (같은 자료를 두 번 쓰지 않게)."""
    if running():
        from fastapi import HTTPException

        raise HTTPException(status_code=409, detail=BUSY)


def check(now: datetime) -> tuple[bool, str, date]:
    """오늘 자동 수집할 차례인지 → (할지, 이유, 이번 주 마감일)."""
    today = now.date()
    period = report_period(today)
    end = period.period_end
    if not enabled():
        return False, "자동 수집이 꺼져 있어요", end
    if today >= end:
        # 마감일 당일, 또는 토·일(막 끝난 주)
        return False, "마감일에는 담당자가 직접 [자동 수집·분석]을 눌러 주세요", end
    if now.time() < RUN_AT:
        return False, f"오늘 오전 {RUN_AT.hour}시에 자동 수집해요", end
    run = local_db.run_for_week(end)
    if run is not None and run.closed_at:
        return False, "마감한 주차예요", end
    s = load_state()
    if s.day == today:
        if s.ok:
            return False, "오늘 자동 수집을 마쳤어요", end
        if s.tries >= MAX_TRIES:
            return False, f"오늘 자동 수집이 {MAX_TRIES}번 실패했어요: {s.message}", end
        if s.at is not None and now - s.at < RETRY_AFTER:
            return False, "자동 수집이 실패해 1시간 뒤 다시 해요", end
    return True, "오늘 자동 수집할 차례예요", end


def run_once(now: datetime) -> AutoState:
    """화면의 [자동 수집·분석]과 같은 순서: 출처 수집 → 선별·고객사 찾기 → 법령 → 요약."""
    # 여기서 불러온다: collect/router.py가 이 파일을 불러와서 서로 불러오는 고리를 피한다
    from app.b1_select import pipeline
    from app.b1_select.collect import carry_over, service
    from app.b1_select.law import ai_summary
    from app.b1_select.law import service as law_service

    today = now.date()
    prev = load_state()
    state = AutoState(day=today, tries=(prev.tries if prev.day == today else 0) + 1)
    try:
        run = local_db.open_current_run(today, AUTO_USER)
        state.run_id, state.week_label = run.id, run.week_label
        # ① 출처 수집: 켜져 있고 수동이 아닌 출처만 (법령은 ③에서). 화면 버튼과 같다.
        ids = [
            s["id"]
            for s in service.source_config()
            if s.get("enabled") and s.get("mode", "manual") != "manual" and s["id"] != "law_api"
        ]
        results = service.collect(run.id, ids)
        carry_over.carry_over(run.id)
        state.failed_sources = [f"{r.source}({r.message})" for r in results if r.status == "failed"]
        # ② 선별 → 추출 → 고객사 판단 (고객사 목록을 못 읽으면 여기서 멈춘다: 503)
        a = pipeline.analyze(run.id)
        state.total, state.relevant = a.total, a.relevant
        state.review_needed, state.irrelevant = a.review_needed, a.irrelevant
        # ③ 법령 개정
        law = law_service.fetch(run.id)
        state.laws_added = law.added
        state.failed_sources += [f"법제처({e})" for e in law.errors]
        # ④ 법령·공문 요약 (없는 것만 만든다. 실패해도 수집은 된 것으로 본다)
        try:
            ai_summary.build(run.id)
        except Exception as e:  # noqa: BLE001 - 요약 실패는 화면에서 원문 보기로 대신한다
            log.warning("자동 수집: 요약 실패 %s", e)
        state.ok = True
        state.message = "자동 수집·분석 완료" + (
            f" · 실패 출처 {len(state.failed_sources)}곳" if state.failed_sources else ""
        )
    except Exception as e:  # noqa: BLE001 - 뒤쪽 일꾼이 멈추지 않게 이유를 남기고 다음에 다시
        state.ok = False
        state.message = str(getattr(e, "detail", "") or e)
        log.warning("자동 수집 실패: %s", state.message)
    state.at = now  # 시작 시각 (다시 시도 1시간 계산 기준)
    _save_state(state)
    return state


def run_if_due(now: datetime | None = None) -> AutoStatus:
    """차례면 한 번 돌리고, 아니면 그대로 상태만 돌려준다. 이미 도는 중이면 기다리지 않는다."""
    now = now or local_db.now_kst()
    due, _, _ = check(now)
    if due and _lock.acquire(blocking=False):
        try:
            if check(now)[0]:  # 자물쇠를 잡는 사이 다른 쪽이 끝냈을 수 있다
                run_once(now)
        finally:
            _lock.release()
    return status(now)


def status(now: datetime | None = None) -> AutoStatus:
    now = now or local_db.now_kst()
    due, reason, end = check(now)
    return AutoStatus(
        enabled=enabled(),
        running=running(),
        last=load_state(),
        due_today=due,
        reason=reason,
        deadline=end,
    )


def next_wake(now: datetime) -> datetime:
    """다음에 깨어 확인할 때: 오늘 실패해 다시 할 차례가 남았으면 1시간 뒤, 아니면 다음 오전 9시."""
    s = load_state()
    if s.day == now.date() and not s.ok and s.tries < MAX_TRIES and s.at is not None:
        return max(s.at + RETRY_AFTER, now)
    nine = now.replace(hour=RUN_AT.hour, minute=RUN_AT.minute, second=0, microsecond=0)
    return nine if now < nine else nine + timedelta(days=1)


def _loop(stop: threading.Event) -> None:
    if stop.wait(FIRST_CHECK_SEC):
        return
    while True:
        try:
            run_if_due()
        except Exception as e:  # noqa: BLE001 - 일꾼은 계속 산다
            log.warning("자동 수집 확인 실패: %s", e)
        now = local_db.now_kst()
        wait = max((next_wake(now) - now).total_seconds(), 1.0)
        if stop.wait(wait):
            return


def start() -> threading.Event | None:
    """서버가 켜질 때 한 번 부른다 (main.py lifespan). 멈추려면 돌려준 Event를 set().

    테스트 중(pytest)이거나 B1_AUTO_COLLECT=off면 띄우지 않는다(테스트가 실제 사이트를
    부르지 않게). 두 번 불러도 하나만 뜬다.
    """
    global _started
    if _started or not enabled() or "PYTEST_CURRENT_TEST" in os.environ:
        return None
    _started = True
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop,), name="b1-auto-collect", daemon=True).start()
    return stop
