"""B2-07 오늘의 팁 엔드포인트 (P2). 주제 고르기 → 초안 → 담당자가 다듬어 저장.

저장한 글만 보고서 섹션 3에 들어간다 (근거 검사는 report/section3_tip.py).
발송·승인은 여기서 하지 않는다.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.b2_mail.input import B1Unavailable, load_customer_names, load_selection
from app.b2_mail.report.past import PastText, past_texts
from app.b2_mail.report.service import set_tip
from app.b2_mail.tips.topics import Topic, config, fixed_topics, week_topics
from app.b2_mail.tips.upload import SummarizeIn, UploadProblem, summarize
from app.b2_mail.tips.writer import TipDraft, ai_draft, has_placeholder, rule_draft
from app.core.auth.deps import current_token
from app.core.period import shown_period
from app.core.storage import repo
from app.core.storage.local_db import get_run

router = APIRouter()


class TopicsOut(BaseModel):
    topics: list[Topic]
    suggested_id: str | None = None  # 화면이 미리 골라 둘 주제 (저장은 담당자가)
    week_error: str | None = None  # b1 결과를 못 읽으면 고정 주제만 준다


class DraftBody(BaseModel):
    topic_id: str
    use_ai: bool = True  # 화면이 열릴 때 미리 채우는 초안은 False (AI 비용 없이 규칙 초안)


class TipBody(BaseModel):
    tip: str | None = None
    topic_id: str | None = None  # 이 글을 만든 주제 (직접 쓴 글이면 None)


def week_no(run_id: int) -> int:
    """추천 순서 번호: 표기 시작 월요일로 센 주 번호. 실행이 없으면 실행 번호.

    #105 리뷰(12/5): 실행 번호로 돌리면 같은 주에 실행을 다시 만들 때 추천 주제가 바뀐다.
    같은 주는 몇 번 다시 만들어도 같은 주제, 다음 주는 다음 주제가 되게 주 번호로 돌린다.
    """
    run = get_run(run_id)
    if run is None:
        return run_id
    # 수집 시작은 12/7부터 토요일이라 끝날(금)로 월요일을 구한다. 옛 실행(월~일)과 번호가 같다.
    monday, _ = shown_period(date.fromisoformat(run.period_end))
    return (monday.toordinal() - 1) // 7 + 1


def suggest(order: int, week: list[Topic], fixed: list[Topic]) -> str | None:
    """고정 주제(일반 검역 지식)를 주 번호(order) 순서로 하나. 고정 주제가 없을 때만 이번 주 주제.

    12/5 KHW 결정: 과거 메일 10통의 팁은 모두 그 주 부적합을 다시 설명하지 않는 독립된 일반
    지식이었다(GLUTEN FREE·검사기관·정밀검사 면제 등). 이번 주 주제는 목록에서 고를 수 있게 남긴다.
    (11/30 "부적합 주제 먼저"를 바꿈)
    """
    if fixed:
        return fixed[(order - 1) % len(fixed)].id
    return week[0].id if week else None


def _topics(run_id: int, token: str | None, source: str) -> TopicsOut:
    fixed = fixed_topics()
    try:
        week = week_topics(load_selection(run_id, token, source))
    except B1Unavailable as e:
        return TopicsOut(
            topics=fixed, suggested_id=suggest(week_no(run_id), [], fixed), week_error=str(e)
        )
    return TopicsOut(topics=[*fixed, *week], suggested_id=suggest(week_no(run_id), week, fixed))


@router.get("/runs/{run_id}/tips/topics", response_model=TopicsOut)
def topics(
    run_id: int, token: Annotated[str | None, Depends(current_token)], source: str = "api"
) -> TopicsOut:
    """이번 주 자료에서 만든 주제 + 고정 주제."""
    return _topics(run_id, token, source)


@router.post("/runs/{run_id}/tips/draft", response_model=TipDraft)
def make_draft(
    run_id: int,
    body: DraftBody,
    token: Annotated[str | None, Depends(current_token)],
    source: str = "api",
) -> TipDraft:
    """고른 주제의 초안 (AI가 꺼져 있으면 규칙 초안). 저장하지 않는다."""
    found = next((t for t in _topics(run_id, token, source).topics if t.id == body.topic_id), None)
    if found is None:
        raise HTTPException(status_code=404, detail="주제를 찾지 못했습니다")
    return ai_draft(found) if body.use_ai else rule_draft(found)


@router.post("/runs/{run_id}/tips/summarize", response_model=TipDraft)
def summarize_upload(
    run_id: int,
    body: SummarizeIn,
    token: Annotated[str | None, Depends(current_token)],
    source: str = "api",
) -> TipDraft:
    """'AI활용 주간 검역 정보 만들기': 올린 자료 요약 초안 (SAMC 12/10). 저장하지 않는다.

    고객사 이름은 가리거나(글) 검사해 막는다(PDF). 사진·스캔 PDF는 담당자 체크가 있어야 보낸다.
    """
    if get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="주간 실행을 찾지 못했습니다")
    try:
        names = load_customer_names(token, source)
    except B1Unavailable as e:  # 고객사 이름을 모르면 가릴 수 없으니 보내지 않는다
        raise HTTPException(status_code=503, detail=str(e)) from e
    try:
        return summarize(body, names)
    except UploadProblem as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e


@router.get("/runs/{run_id}/tip", response_model=TipBody)
def get_tip(run_id: int) -> TipBody:
    """저장해 둔 팁 (화면을 다시 열 때 글상자에 채운다)."""
    saved = repo.get_report(run_id) or {}
    return TipBody(tip=saved.get("tip"), topic_id=saved.get("tip_topic"))


@router.get("/runs/{run_id}/tip/past", response_model=list[PastText])
def get_past_tips(run_id: int) -> list[PastText]:
    """[주제 고르기]의 '지난 안내': 예전 주에 저장한 팁 글, 기간 제한 없이 (12/8 미팅)."""
    return past_texts("tip", run_id, {t.id: t.title for t in fixed_topics()})


@router.put("/runs/{run_id}/tip", response_model=TipBody)
def put_tip(run_id: int, body: TipBody) -> TipBody:
    if has_placeholder(body.tip):
        raise HTTPException(status_code=422, detail=config()["texts"]["warn_placeholder"])
    set_tip(run_id, body.tip, body.topic_id)
    return TipBody(tip=body.tip or None, topic_id=body.topic_id if body.tip else None)
