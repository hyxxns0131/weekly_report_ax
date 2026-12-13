"""분석 순서(분류 → 추출 → 고객사 판단)와 재실행 규칙 (AGENTS.md 5-6, LSH).

- 분석 실행: 모든 원문을 분류하고, 관련·검토 필요만 추출·고객사 판단.
  부적합·검사지시는 고객사 판단 뒤 AI 라벨을 고객사 기준으로 다시 정한다(classify/by_customer.py).
- 선별을 바꾸면: 그 항목의 추출 → 고객사 판단을 다시. 무관이 되면 AI 판단을 지운다.
- 추출 칸을 바꾸면: 그 항목의 고객사 판단만 다시.
- AI 교차검증(match/cross_check, 12-12): 분석 끝에서 규칙 판단 바로 다음에 돈다.
  추출 칸을 바꾸면 그 항목만 다시 묻고, 규칙만 다시 돌 때는 저장해 둔 AI 답을 다시 붙인다.
- final_*는 어떤 재실행에서도 덮어쓰지 않는다.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.b1_select import closed
from app.b1_select.classify.by_customer import MARK, TARGET, relabel
from app.b1_select.classify.service import classify_item
from app.b1_select.collect import auto
from app.b1_select.extract.service import extract_item
from app.b1_select.match.cross_check import service as cross_check
from app.b1_select.match.customers import load_customers, load_error
from app.b1_select.match.service import clear_item, match_item
from app.core.schema import Label
from app.core.storage import local_db, repo

router = APIRouter()


class AnalyzeResult(BaseModel):
    total: int
    relevant: int
    review_needed: int
    irrelevant: int
    matches: int
    cross_check: str = ""  # AI 교차검증 결과 한 줄 (못 쓰면 그 이유)


def _effective(item_id: str) -> Label | None:
    sel = repo.get_selection(item_id)
    return (sel.final_label or sel.ai_label) if sel else None


def stop_if_no_customers() -> None:
    """고객사 목록(드라이브)을 못 읽으면 판단하지 않는다 (12-09). 빈 목록으로 판단하면 계약
    고객사 판단이 지워지고 항목이 무관으로 바뀌어 메일에서 조용히 빠진다."""
    why = load_error()
    if why:
        raise HTTPException(status_code=503, detail=why)


def analyze(run_id: int) -> AnalyzeResult:
    stop_if_no_customers()
    customers = load_customers()
    counts = {Label.relevant: 0, Label.review_needed: 0, Label.irrelevant: 0}
    raws = repo.list_raw(run_id)
    for raw in raws:
        classify_item(raw.id, raw.title, raw.body)
        if (_effective(raw.id) or Label.review_needed) == Label.irrelevant:
            clear_item(raw.id)
        else:
            extract_item(raw)
            match_item(raw.id, customers)
            relabel(raw.id)
    ai = cross_check.after_analyze(run_id)  # 규칙 판단 바로 다음 (사람·ai_review 확정 전)
    for raw in raws:
        counts[_effective(raw.id) or Label.review_needed] += 1
    return AnalyzeResult(
        total=len(raws),
        relevant=counts[Label.relevant],
        review_needed=counts[Label.review_needed],
        irrelevant=counts[Label.irrelevant],
        matches=len(repo.list_matches(run_id)),
        cross_check=ai,
    )


def after_selection(run_id: int, item_id: str) -> None:
    raw = repo.get_raw(item_id)
    if raw is None:
        return
    if _effective(item_id) == Label.irrelevant:
        clear_item(item_id)
        return
    extract_item(raw)
    match_item(item_id)
    relabel(item_id)
    cross_check.replay(run_id, {item_id})


def after_extracted(run_id: int, item_id: str) -> None:
    match_item(item_id)
    relabel(item_id)
    if not cross_check.run(run_id, {item_id}).ok:  # 입력이 바뀌었으니 다시 묻고, 못 쓰면 옛 답
        cross_check.replay(run_id, {item_id})


class RejudgeResult(BaseModel):
    checked: int
    changed: int


def rejudge(run_id: int) -> RejudgeResult:
    """분류는 그대로 두고 부적합·검사지시의 고객사 판단과 AI 라벨만 지금 기준으로 다시 정한다.

    화면(/collect)을 열 때 부른다. 담당자가 분석을 다시 누르지 않아도 고객사 설정·판단 규칙
    변경이 바로 반영된다. LLM 분류는 다시 부르지 않고, 추출이 없을 때만 추출한다.
    담당자가 무관으로 확정한 항목은 건드리지 않고, final_*는 덮어쓰지 않는다(AGENTS.md 0-5).
    △ 후보를 ✔로 확정하는 일(confirm_candidates)은 여기서 하지 않는다. 담당자가 [관련으로]를
    누를 때만 한다(12-09 KHW 리뷰: 나중에 생긴 후보가 담당자 손을 거치지 않고 메일에 들어가므로).
    """
    stop_if_no_customers()
    customers = load_customers()
    checked = changed = 0
    for raw in repo.list_raw(run_id):
        sel = repo.get_selection(raw.id)
        if sel is None or sel.final_label == Label.irrelevant:
            continue
        if sel.ai_category not in TARGET or (
            MARK not in sel.ai_reason and sel.ai_label != Label.relevant
        ):
            # 식약처 공지·정책 소식, 수집 규칙이 검토 필요로 본 항목 (12-09 사용자 요청):
            # 라벨은 그대로 두고 고객사 후보만 지금 키워드로 다시 찾는다.
            # [분석]을 다시 안 눌러도 된다.
            if (sel.final_label or sel.ai_label) != Label.irrelevant:
                if repo.get_extracted(raw.id) is None:
                    extract_item(raw)
                match_item(raw.id, customers)
                cross_check.replay(run_id, {raw.id})
                checked += 1
            continue
        before = sel.ai_label
        if repo.get_extracted(raw.id) is None:
            extract_item(raw)
        match_item(raw.id, customers)
        cross_check.replay(run_id, {raw.id})
        checked += 1
        if relabel(raw.id) != before:
            changed += 1
    return RejudgeResult(checked=checked, changed=changed)


@router.post("/runs/{run_id}/rejudge", response_model=RejudgeResult)
def rejudge_endpoint(run_id: int) -> RejudgeResult:
    if local_db.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.")
    if closed.is_closed(run_id):  # 마감한 주는 그때 판단 그대로 (12-10, closed.py)
        return RejudgeResult(checked=0, changed=0)
    return rejudge(run_id)


@router.post("/runs/{run_id}/analyze", response_model=AnalyzeResult)
def analyze_endpoint(run_id: int) -> AnalyzeResult:
    if local_db.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.")
    closed.stop_if_closed(run_id)
    auto.stop_if_running()  # 자동 수집이 도는 중이면 409 (12-10)
    return analyze(run_id)
