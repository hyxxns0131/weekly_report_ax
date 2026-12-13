"""B2-01 보고서 조립 엔드포인트."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.b2_mail.input import B1Unavailable, load_reannounce_candidates, load_selection
from app.b2_mail.report import past, section2_law, service
from app.core.auth.deps import current_token

router = APIRouter()


@router.post("/runs/{run_id}/report", response_model=service.ReportOut)
def build_report(
    run_id: int, token: Annotated[str | None, Depends(current_token)], source: str = "api"
) -> service.ReportOut:
    try:
        out, _ = service.build(run_id, token, source)
    except B1Unavailable as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e
    return out


class ReannounceBody(BaseModel):
    text: str | None = None


@router.get("/runs/{run_id}/report/reannounce", response_model=ReannounceBody)
def get_reannounce(run_id: int) -> ReannounceBody:
    """저장해 둔 재안내 글 (없으면 text=None)."""
    return ReannounceBody(text=service.get_reannounce(run_id))


@router.put("/runs/{run_id}/report/reannounce", response_model=ReannounceBody)
def put_reannounce(run_id: int, body: ReannounceBody) -> ReannounceBody:
    """새 개정이 없는 주에 섹션 2에 넣을 재안내 글 저장 (비우면 지움). 다시 조립하면 반영."""
    service.set_reannounce(run_id, body.text)
    return body


@router.get(
    "/runs/{run_id}/report/reannounce/options",
    response_model=list[section2_law.ReannounceOption],
)
def get_reannounce_options(
    run_id: int, token: Annotated[str | None, Depends(current_token)], source: str = "api"
) -> list[section2_law.ReannounceOption]:
    """재안내 칸 고르기 목록: b1 재안내 후보를 메일 양식 글로 (B2-01, b1 #165, 12/11).

    후보 = 예전에 안내한 법령 중 시행일이 마감일 기준 앞뒤 6개월 안 (b1 law/announced.py).
    정렬(곧 시행 가까운 순 → 이미 시행 최근 순)은 b1이 해서 주므로 순서를 그대로 둔다.
    """
    try:
        rows = load_reannounce_candidates(run_id, token, source)
    except B1Unavailable as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e
    return [
        section2_law.reannounce_option(r["item"]).model_copy(
            update={
                "when": r.get("when"),
                "last_announced": r.get("last_announced"),
                "how": r.get("how"),
            }
        )
        for r in rows
    ]


@router.get("/runs/{run_id}/report/reannounce/past", response_model=list[past.PastText])
def get_past_reannounce(run_id: int) -> list[past.PastText]:
    """[지난 재안내 불러오기]: 예전 주에 저장한 재안내 글, 기간 제한 없이 (12/8 미팅)."""
    return past.past_texts("reannounce", run_id)


class SectionOrderBody(BaseModel):
    order: list[str]  # 섹션 이름: unfit, inspection, law, tip (부적합은 늘 맨 앞으로 고쳐 저장)
    # [이번 주 빼기]로 뺀 섹션 (이 주에만, 부적합은 뺄 수 없음). 보내지 않으면(None) 그대로 둔다
    dropped: list[str] | None = None


@router.get("/runs/{run_id}/report/order", response_model=SectionOrderBody)
def get_order(run_id: int) -> SectionOrderBody:
    """저장해 둔 섹션 순서 (없으면 기본 순서)와 이번 주 뺀 섹션."""
    return SectionOrderBody(
        order=service.get_section_order(run_id), dropped=service.get_section_dropped(run_id)
    )


@router.put("/runs/{run_id}/report/order", response_model=SectionOrderBody)
def put_order(run_id: int, body: SectionOrderBody) -> SectionOrderBody:
    """섹션 순서·이번 주 뺀 섹션 저장. 다시 조립하면 메일 본문(번호 포함)에 반영된다."""
    order, dropped = service.set_section_order(run_id, body.order, body.dropped)
    return SectionOrderBody(order=order, dropped=dropped)


class CountsOut(BaseModel):
    # 메일에 들어가는 섹션만: {"unfit": 3, "law": 1, …}. 내용이 없어 빠지는 섹션은 키가 없다
    counts: dict[str, int]


@router.get("/runs/{run_id}/report/counts", response_model=CountsOut)
def get_counts(
    run_id: int, token: Annotated[str | None, Depends(current_token)], source: str = "api"
) -> CountsOut:
    """[보고서 조립] 전에 섹션별 건수(빠지는 섹션)를 본다. 보고서는 저장하지 않는다."""
    try:
        return CountsOut(counts=service.section_counts(run_id, token, source))
    except B1Unavailable as e:
        raise HTTPException(status_code=e.status_code, detail=str(e)) from e


class ReadyOut(BaseModel):
    blocked: bool  # True면 [보고서 조립]·[메일 초안 만들기]를 잠근다
    message: str | None = None  # b1이 준 안내 문구 (검토 필요 N건 등)
    built: bool = False  # 이 주에 조립한 보고서가 있으면 True (버튼 이름 [보고서 재조립])


@router.get("/runs/{run_id}/report/ready", response_model=ReadyOut)
def get_ready(
    run_id: int, token: Annotated[str | None, Depends(current_token)], source: str = "api"
) -> ReadyOut:
    """b1 결과를 지금 쓸 수 있는지만 본다 (보고서는 만들지 않는다).

    잠그는 것은 '검토 필요가 남음'(409)뿐이다. b1이 꺼져 있는 등 다른 오류는 잠그지 않고,
    [보고서 조립]을 눌렀을 때 오류 칸에 그대로 보여 준다.
    """
    built = service.is_built(run_id)
    try:
        load_selection(run_id, token, source)
    except B1Unavailable as e:
        if e.status_code == 409:
            return ReadyOut(blocked=True, message=str(e), built=built)
    return ReadyOut(blocked=False, built=built)
