"""주간 실행·현황·단계 바 (C-06). 현황 화면과 단계 바가 같은 응답을 읽는다 (DESIGN.md 1-0·3장)."""

from typing import Literal

from pydantic import BaseModel

from app.core.storage import local_db
from app.core.storage.local_db import RunCounts, RunMail

Group = Literal["b1", "b2"]
StepState = Literal["waiting", "current", "done"]


class StepStatus(BaseModel):
    key: str  # components/ui/steps.ts의 key와 같다
    group: Group
    name: str
    state: StepState
    done: bool
    note: str  # 단계 바 칸 아래 작은 글 ("검토 필요 1건" 등)


class Todo(BaseModel):
    key: str
    text: str
    count: int
    href: str
    group: Group
    # 메일 할 일이면 어느 메일인지 (12/6). 화면이 고객사 표시 이름을 붙이고 그 메일로 바로 간다.
    mails: list[RunMail] = []


class RunStatus(BaseModel):
    run: local_db.RunRow
    counts: RunCounts
    steps: list[StepStatus]
    current: dict[Group, str | None]  # 탭마다 지금 단계 key (모두 끝났으면 None)
    materials_ready: bool  # 메일로 넘어갈 만큼 자료 선별이 끝났는지 (b1 잠금과 같은 기준)
    todos: list[Todo]  # 사람이 확인할 일 (0건은 뺀다)


def _steps(c: RunCounts) -> list[tuple[str, Group, str, bool, str]]:
    """(key, group, 이름, 끝남, 상태 글)."""
    sel_parts = [
        f"수집 실패 {c.collect_failed}곳" if c.collect_failed else "",
        f"검토 필요 {c.review_needed}건" if c.review_needed else "",
        f"확인 필요 {c.empty_fields}칸" if c.empty_fields else "",
    ]
    sel_note = " · ".join(p for p in sel_parts if p) or (
        f"관련 {c.relevant}건" if c.selected else (f"{c.raw_items}건" if c.raw_items else "")
    )
    total_mail = c.drafts
    done_mail = c.approved + c.sent
    return [
        # 수집·선별·추출은 /collect 버튼 하나로 같이 돌아서 한 단계로 본다 (11/26 합침)
        (
            "select",
            "b1",
            "자료 선별",
            # 12/11 HS: 빈 칸('확인 필요')은 메일을 막지 않으므로 단계 완료 조건에서 뺀다.
            # 빈 칸 수는 상태 글과 '사람이 확인할 일'에 그대로 보인다.
            c.raw_items > 0 and c.selected >= c.raw_items and c.review_needed == 0,
            sel_note,
        ),
        # 고객사 판단·법령 정리 단계는 12/8 자료 선별(/collect/) 한 화면으로 합쳤다 (LSH 요청,
        # KHW 승인). 고객사·법령 확인은 b1 result.py 잠금(검토 필요 0 + 법령 [확인])이 맡는다.
        ("report", "b2", "보고서 조립", c.report_done, "조립됨" if c.report_done else ""),
        # 12/8 KHW: 예전 '메일 초안'과 '승인·복사'를 '메일 확인·승인' 하나로 합쳤다.
        # 메일을 모두 승인(또는 발송)하면 끝. 경고가 남으면 경고를 먼저 보여 준다.
        (
            "draft",
            "b2",
            "메일 확인·승인",
            total_mail > 0 and done_mail == total_mail,
            f"경고 {c.draft_warnings}건 · 승인 {done_mail}/{total_mail}"
            if c.draft_warnings
            else (f"승인 {done_mail}/{total_mail}" if total_mail else ""),
        ),
        # 검증(evaluate)은 12/3 KHW 결정으로 단계에서 뺐다 (화면 /evaluate/는 개발용으로 남김)
    ]


def _todos(c: RunCounts, mails: list[RunMail]) -> list[Todo]:
    items = [
        Todo(
            key="review_needed",
            text=f"자료 선별에서 '검토 필요' {c.review_needed}건을 정해 주세요",
            count=c.review_needed,
            href="/collect/?label=review_needed",
            group="b1",
        ),
        Todo(
            key="empty_fields",
            text=f"자료 선별에서 '확인 필요' 빈 칸 {c.empty_fields}개를 채워 주세요",
            count=c.empty_fields,
            href="/collect/",
            group="b1",
        ),
        Todo(
            key="law_mismatch",
            text=f"법령 대조 불일치 {c.law_mismatch}건을 공문과 맞춰 봐 주세요",
            count=c.law_mismatch,
            href="/collect/",
            group="b1",
        ),
        Todo(
            key="draft_warnings",
            text=f"메일 초안 경고 {c.draft_warnings}건을 확인해 주세요",
            count=c.draft_warnings,
            href="/drafts/?step=draft",
            group="b2",
            mails=[m for m in mails if m.status == "draft" and m.warnings > 0],
        ),
        Todo(
            key="approval_waiting",
            text=f"승인 기다리는 메일 {c.approval_waiting}통",
            count=c.approval_waiting,
            href="/drafts/?step=draft",
            group="b2",
            mails=[m for m in mails if m.status == "draft"],
        ),
    ]
    return [t for t in items if t.count > 0]


def run_status(run: local_db.RunRow) -> RunStatus:
    c = local_db.run_counts(run.id)
    raw = _steps(c)
    current: dict[Group, str | None] = {"b1": None, "b2": None}
    for key, group, _, done, _ in raw:
        if not done and current[group] is None:
            current[group] = key
    steps = [
        StepStatus(
            key=key,
            group=group,
            name=name,
            done=done,
            state="done" if done else ("current" if current[group] == key else "waiting"),
            note=note,
        )
        for key, group, name, done, note in raw
    ]
    return RunStatus(
        run=run,
        counts=c,
        steps=steps,
        current=current,
        # 12/10 KHW: 자료 선별 화면(b1 잠금)과 같은 기준. 추출 칸 '확인 필요'는 메일에
        # "확인 필요"로 나가도 되는 칸이라 잠그지 않는다 (단계 바에는 "확인 필요 N칸"으로 남는다)
        materials_ready=c.raw_items > 0 and c.selected >= c.raw_items and c.review_needed == 0,
        todos=_todos(c, local_db.run_mails(run.id)),
    )
