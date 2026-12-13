"""B2-07 오늘의 팁 엔드포인트 (P2). 주제 고르기 → 초안 → 담당자가 다듬어 저장.

저장한 글만 보고서 섹션 3에 들어간다 (근거 검사는 report/section3_tip.py).
발송·승인은 여기서 하지 않는다.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.b2_mail.input import B1Unavailable, load_customer_names, load_selection
from app.b2_mail.report.past import PastText
from app.b2_mail.report.service import set_tip
from app.b2_mail.tips.past_list import past_tips, warn_text
from app.b2_mail.tips.topics import (
    Topic,
    TopicIn,
    TopicProblem,
    add_topic,
    categories,
    config,
    delete_topic,
    fixed_topics,
    update_topic,
)
from app.b2_mail.tips.upload import SummarizeIn, UploadProblem, summarize
from app.b2_mail.tips.writer import TipDraft, ai_draft, has_placeholder, rule_draft
from app.core.auth.deps import current_token
from app.core.period import shown_period
from app.core.storage import repo
from app.core.storage.local_db import get_run

router = APIRouter()

# 팁 재료로 고를 수 있는 이번 주 게시판 글 (12/12 KHW).
# 정책소식·뉴스레터는 그 주 소식이라 팁 재료로 쓴다. 법령 글(식약처 제개정고시·공고)은
# 넣지 않는다(법령 섹션은 법제처 법령만). 이름은 b1 sources.json과 같게.
BOARD_SOURCES = {
    "impfood_law_policy": "정보마루 관련법령·정책소식",
    "gyeongin_newsletter": "경인청 수입검사 뉴스레터",
}


class BoardPost(BaseModel):
    item_id: str
    source: str
    source_name: str
    title: str
    body: str
    posted_at: date | None = None
    url: str | None = None


class BoardPostsOut(BaseModel):
    items: list[BoardPost]


class TopicsOut(BaseModel):
    topics: list[Topic]
    categories: list[str]  # 분야 순서 (12/10: [분야 ▾][주제 ▾] 두 단계로 고른다)
    suggested_id: str | None = None  # 화면이 미리 골라 둘 주제 (저장은 담당자가)


class PastTipsOut(BaseModel):
    items: list[PastText]
    warn: str  # 기준이 바뀌기 전 글에 붙이는 경고 문구 (config 한 곳)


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


def suggest(order: int, fixed: list[Topic]) -> str | None:
    """고정 주제(일반 검역 지식, 추가 주제 포함)를 주 번호(order) 순서로 하나.

    12/5 KHW 결정: 과거 메일 10통의 팁은 모두 그 주 부적합을 다시 설명하지 않는 독립된 일반
    지식이었다. 12/10 KHW: '이번 주 자료에서' 주제는 지웠다.
    """
    return fixed[(order - 1) % len(fixed)].id if fixed else None


@router.get("/runs/{run_id}/tips/topics", response_model=TopicsOut)
def topics(run_id: int) -> TopicsOut:
    """고정 주제(기본 + 이 PC에서 추가한 주제)와 분야."""
    fixed = fixed_topics()
    return TopicsOut(
        topics=fixed, categories=categories(fixed), suggested_id=suggest(week_no(run_id), fixed)
    )


def _topic_error(e: TopicProblem) -> HTTPException:
    return HTTPException(status_code=e.status, detail=str(e))


@router.post("/tips/topics", response_model=Topic)
def create_topic(body: TopicIn) -> Topic:
    """[+ 주제 추가]: 제목·분야·설명·근거 링크(1개 이상). 이 PC(data/)에 저장한다."""
    try:
        return add_topic(body)
    except TopicProblem as e:
        raise _topic_error(e) from e


@router.patch("/tips/topics/{topic_id}", response_model=Topic)
def edit_topic(topic_id: str, body: TopicIn) -> Topic:
    """[고치기]: 추가 주제는 모든 칸, 기본 주제는 '기준 바뀐 날짜'만."""
    try:
        return update_topic(topic_id, body)
    except TopicProblem as e:
        raise _topic_error(e) from e


@router.delete("/tips/topics/{topic_id}", status_code=204)
def remove_topic(topic_id: str) -> None:
    """[지우기]: 추가 주제만. 그 주제로 쓴 지난 글은 '지난 팁'에 남는다."""
    try:
        delete_topic(topic_id)
    except TopicProblem as e:
        raise _topic_error(e) from e


@router.post("/runs/{run_id}/tips/draft", response_model=TipDraft)
def make_draft(run_id: int, body: DraftBody) -> TipDraft:
    """고른 주제의 초안 (AI가 꺼져 있으면 규칙 초안). 저장하지 않는다."""
    found = next((t for t in fixed_topics() if t.id == body.topic_id), None)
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


@router.get("/runs/{run_id}/tips/board", response_model=BoardPostsOut)
def board_posts(
    run_id: int,
    token: Annotated[str | None, Depends(current_token)],
    source: str = "api",
) -> BoardPostsOut:
    """'AI활용 주간 검역 정보 만들기'의 [이번 주 게시판 글에서 고르기] (12/12 KHW).

    b1 결과(자료 선별에서 '관련'으로 정한 글)에서 정책소식·뉴스레터 글만, 최근 글이 먼저.
    b1이 아직 넘길 수 없으면(검토 필요가 남음 등) 그 이유를 그대로 돌려준다.
    """
    try:
        ws = load_selection(run_id, token, source)
    except B1Unavailable as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e
    posts = [
        BoardPost(
            item_id=i.raw.id,
            source=i.raw.source.value,
            source_name=BOARD_SOURCES[i.raw.source.value],
            title=i.raw.title,
            body=i.raw.body,
            posted_at=i.raw.posted_at,
            url=i.raw.url,
        )
        for i in ws.items
        if i.raw.source.value in BOARD_SOURCES
    ]
    posts.sort(key=lambda p: p.posted_at or date.min, reverse=True)
    return BoardPostsOut(items=posts)


@router.get("/runs/{run_id}/tip", response_model=TipBody)
def get_tip(run_id: int) -> TipBody:
    """저장해 둔 팁 (화면을 다시 열 때 글상자에 채운다)."""
    saved = repo.get_report(run_id) or {}
    return TipBody(tip=saved.get("tip"), topic_id=saved.get("tip_topic"))


@router.get("/runs/{run_id}/tip/past", response_model=PastTipsOut)
def get_past_tips(run_id: int) -> PastTipsOut:
    """[지난 팁 불러오기]: 예전 주에 저장한 팁 글 + 과거 메일 10통의 팁 글 (12/10 KHW)."""
    return PastTipsOut(items=past_tips(run_id), warn=warn_text())


@router.put("/runs/{run_id}/tip", response_model=TipBody)
def put_tip(run_id: int, body: TipBody) -> TipBody:
    if has_placeholder(body.tip):
        raise HTTPException(status_code=422, detail=config()["texts"]["warn_placeholder"])
    set_tip(run_id, body.tip, body.topic_id)
    return TipBody(tip=body.tip or None, topic_id=body.topic_id if body.tip else None)
