"""주간 실행·현황·알림 엔드포인트 (C-06)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.auth.deps import require_login
from app.core.period import FRIDAY
from app.core.runs import close, deadline, notices
from app.core.runs.service import RunStatus, run_status
from app.core.storage import local_db

router = APIRouter(tags=["core: runs"])


class RunCreate(BaseModel):
    reference_date: date | None = None


@router.post("/runs", response_model=local_db.RunRow)
def create_run(body: RunCreate, user: Annotated[str, Depends(require_login)]) -> local_db.RunRow:
    """기준일을 주면 그 주로 새로 만든다(첫 주차·테스트).

    기준일이 없으면 오늘 날짜의 주차를 돌려준다(없으면 만든다, 12/7).
    월~금은 그 주, 토·일은 막 끝난 주. 마감 여부와 상관없다.
    """
    if body.reference_date is not None:
        return local_db.create_run(body.reference_date.isoformat(), created_by=user)
    return local_db.open_current_run(local_db.now_kst().date(), created_by=user)


@router.get("/runs", response_model=list[local_db.RunRow])
def list_runs() -> list[local_db.RunRow]:
    """보고 주차 드롭다운: 최신 주차가 먼저 (12/7)."""
    return local_db.list_runs()


@router.get("/runs/latest", response_model=local_db.RunRow | None)
def latest_run() -> local_db.RunRow | None:
    return local_db.latest_run()


def _run_or_404(run_id: int) -> local_db.RunRow:
    run = local_db.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.")
    return run


@router.get("/runs/{run_id}/close", response_model=close.CloseCheck)
def close_check(run_id: int) -> close.CloseCheck:
    """마감 체크리스트 (12/7)."""
    return close.check(_run_or_404(run_id))


@router.post("/runs/{run_id}/close", response_model=local_db.RunRow)
def close_run(run_id: int, user: Annotated[str, Depends(require_login)]) -> local_db.RunRow:
    """그 주를 마감(메일을 다 예약했다는 기록)하고 그 주 실행을 돌려준다.

    안 보낸 메일이 있으면 409. 다음 주는 열지 않는다(날짜로 열림).
    """
    try:
        return close.close(_run_or_404(run_id), user)
    except close.CloseError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.post("/runs/{run_id}/reopen", response_model=local_db.RunRow)
def reopen_run(run_id: int) -> local_db.RunRow:
    """마감 풀기 (기록만 지운다)."""
    _run_or_404(run_id)
    local_db.reopen_run(run_id)
    return _run_or_404(run_id)


@router.get("/runs/{run_id}/status", response_model=RunStatus)
def get_status(run_id: int) -> RunStatus:
    run = local_db.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.")
    return run_status(run)


@router.get("/runs/{run_id}/notices", response_model=notices.NoticeList)
def get_notices(run_id: int) -> notices.NoticeList:
    if local_db.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.")
    return notices.list_notices(run_id)


class NoticeMark(BaseModel):
    action: notices.NoticeAction
    run_id: int | None = None


@router.patch("/notices/{notice_id:path}", response_model=local_db.NoticeState)
def patch_notice(
    notice_id: str, body: NoticeMark, user: Annotated[str, Depends(require_login)]
) -> local_db.NoticeState:
    """읽음·지움. 기록자는 로그인한 사용자 (DESIGN.md 3-2)."""
    return notices.mark(notice_id, body.run_id, body.action, user)


# ── 마감일과 공휴일 (12/10 KHW) ─────────────────────────
class HolidayIn(BaseModel):
    date: date
    name: str = Field(default="", max_length=30)


@router.get("/runs/{run_id}/deadline", response_model=deadline.Deadline)
def run_deadline(run_id: int) -> deadline.Deadline:
    """그 주 마감일·부적합일자와 공휴일 달력 상태 (이번 주 현황 마감 칸)."""
    return deadline.of_run(_run_or_404(run_id))


class DeadlinePick(BaseModel):
    # 요청 칸 이름은 "date". None이면 자동 마감일로 되돌림 (이름이 날짜 타입과 겹쳐 alias로 받는다)
    day: date | None = Field(default=None, alias="date")


@router.put("/runs/{run_id}/deadline", response_model=deadline.Deadline)
def pick_deadline(run_id: int, body: DeadlinePick) -> deadline.Deadline:
    """그 주 마감일 직접 고르기 (12-11 LSH). 수집 기간·부적합일자·다음 주 시작이 같이 바뀐다."""
    try:
        run = deadline.pick(_run_or_404(run_id), body.day)
    except deadline.PickError as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e
    return deadline.of_run(run)


@router.post("/holidays", response_model=list[deadline.Holiday])
def add_holiday(body: HolidayIn) -> list[deadline.Holiday]:
    """공휴일 직접 넣기 (임시공휴일, 달력을 못 받았을 때).

    마감 전 주의 기간을 바로 다시 계산한다.
    """
    if body.date.weekday() > FRIDAY:
        raise HTTPException(
            status_code=400, detail="토·일요일은 넣지 않아도 돼요. 평일만 넣어 주세요."
        )
    return deadline.add(body.date, body.name)


@router.delete("/holidays/{day}", response_model=list[deadline.Holiday])
def remove_holiday(day: date) -> list[deadline.Holiday]:
    """직접 넣은 공휴일 지우기. 달력에서 받은 공휴일은 지울 수 없다."""
    if not deadline.remove(day):
        raise HTTPException(status_code=404, detail="직접 넣은 공휴일이 아니에요.")
    return deadline.manual_days()
