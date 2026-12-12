"""b2용 WeeklySelection 내보내기: GET /api/b1/runs/{run_id}/result (AGENTS.md 5-6, LSH).

선별·추출·고객사 판단 결과 + 법령 개정 목록. b2는 이 응답만 쓴다.
메일 탭에 넘기는 기준 (12-03 사용자 결정):
- 항목: 최종 선별(final_label, 없으면 ai_label)이 "관련"인 것만. AI 관련 + 담당자가 무관·검토 필요를
  관련으로 고친 것. 검토 필요·무관은 선별 탭에만 남는다. 부적합·검사지시의 AI 라벨은 고객사
  판단으로 정한다(classify/by_customer.py).
- 법령: 시행일이 보고 기간 안이고(시행일을 모르면 넣고 "확인 필요"로 둔다) 담당자가 요지를
  [확인]·[수정]해 final_summary가 있는 것만 (12-03 사용자 결정).
  확인 전 법령은 선별 화면에만 남는다.
  조문 원문의 HTML 태그(<img> 등)와 법제처 화면 안내문("자세한 내용은 … 버튼을
  이용하십시오")은 지우고, 요지 발췌 끝에 남은 닫히지 않은 괄호 조각("[안 제2. 3. 5) (3) …")은
  뗀다. 저장된 원래 값은 그대로 둔다.
"""

import re
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException

from app.b1_select.law import notices
from app.b1_select.law.summarize import tidy_excerpt
from app.core.schema import Label, LawChange, SelectedItem, Selection, WeeklySelection
from app.core.storage import local_db, repo

router = APIRouter()

TAG = re.compile(r"<[^>]*>")
BLANKS = re.compile(r"\n\s*\n+")


def to_mail(sel: Selection) -> bool:
    return (sel.final_label or sel.ai_label) == Label.relevant


# 법제처 화면 안내문: 고시 내용이 그림으로만 있을 때 나온다 (12-03 KHW 피드백)
# 예) 「식품의 기준 및 규격」의 자세한 내용은 상단 메뉴 "<img …>" 버튼을 이용하십시오.
SCREEN_NOTICE = re.compile(r"^[^\n]*자세한 내용은[^\n]*버튼을\s*이용하십시오\.?[^\n]*$", re.M)


def clean_articles(text: str | None) -> str | None:
    """조문 원문에서 HTML 태그와 법제처 화면 안내문을 지운다. 남는 게 없으면 None("확인 필요")."""
    if not text:
        return text
    return BLANKS.sub("\n", SCREEN_NOTICE.sub("", TAG.sub("", text))).strip() or None


def _day(v: date | str) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def in_period(law: LawChange, start: date | str, end: date | str) -> bool:
    """이번 주 새 법령인가 (12-08 기업 미팅: 공포·고시일 기준, law/new_in_force.py).
    공포일이 없으면 시행일, 둘 다 없으면 이번 주로 본다.
    12-11: 지난 마감일(수집 기간 시작 전날)도 이번 주로 본다. 출처 수집과 같은 규칙
    (12-10 SAMC): 지난 마감일 법령 중 지난주에 받은 것은 법령 확인 때 이미 뺐으므로
    이 회차에 저장된 것은 마감 뒤에 들어온 법령이다 (law/service.py).
    실행 기록의 기간은 문자열("2026-11-23")로 올 수 있다."""
    d = law.promulgated_at or law.effective_at
    return d is None or _day(start) - timedelta(days=1) <= d <= _day(end)


def build(run_id: int) -> WeeklySelection:
    run = local_db.get_run(run_id)
    if run is None:
        raise KeyError(run_id)
    from app.b1_select import closed
    from app.b1_select.law import customers as law_customers  # law.customers가 이 파일을 읽는다

    customers = law_customers.load_customers()
    # 지운 고객사 판단은 메일로 안 감. 마감한 주는 그때 그대로 (closed.py)
    matches = closed.kept(run_id, repo.list_matches(run_id))
    items = []
    for raw in repo.list_raw(run_id):
        sel = repo.get_selection(raw.id)
        # 식약처 공지도 다른 원문 항목처럼 여기로 온다 (12-09, law/notices.py)
        if sel is None or not to_mail(sel):
            continue
        items.append(
            SelectedItem(
                raw=raw,
                selection=sel,
                extracted=repo.get_extracted(raw.id),
                matches=[m for m in matches if m.item_id == raw.id],
            )
        )
    return WeeklySelection(
        run_id=run_id,
        period_start=run.period_start,
        period_end=run.period_end,
        week_label=run.week_label,
        items=items,
        law_changes=[
            law.model_copy(
                update={
                    "articles": clean_articles(law.articles),
                    "ai_summary": tidy_excerpt(law.ai_summary),  # 예전에 저장된 발췌도 정리
                }
            )
            # 기간 안 + 관련 고객사 있음(고객사 메일) 또는 관련 고객사 없음(담당자용 요약에만).
            # 12-09 사용자 결정: 고객사가 없어도 이번 주 새 법령은 담당자가 보고서에서 봐야 한다.
            # 고객사 메일에는 /law/customers의 빈 목록으로 빠진다 (law/customers.for_mail).
            # 검토 필요(△ 후보만)는 메일 탭이 잠겨 여기까지 오지 않는다 (laws_unconfirmed).
            for law in notices.live_laws(run_id)
            if in_period(law, run.period_start, run.period_end)
            and law_customers.state(run_id, law, customers) != Label.review_needed
        ],
    )


def review_left(run_id: int) -> int:
    """최종 판정이 아직 '검토 필요'인 항목 수. 0이 되어야 메일 탭으로 넘긴다 (12-03 사용자 결정).

    12-09: 관련 항목이라도 △ 고객사(담당자가 관련·무관을 안 정함)가 하나라도 남으면 검토 필요로
    센다. 식약처 공지·담당자가 관련으로 정한 뒤 새로 생긴 후보도 같다. 화면 묶음도 같은 기준이다.
    """
    from app.b1_select import closed
    from app.b1_select.classify.by_customer import pending

    n = 0
    for raw in repo.list_raw(run_id):
        sel = repo.get_selection(raw.id)
        if sel is None:
            continue
        label = sel.final_label or sel.ai_label
        if label == Label.review_needed or (
            label == Label.relevant
            and pending(closed.kept(run_id, repo.list_matches_for_item(raw.id)))
        ):
            n += 1
    return n


def laws_unconfirmed(run_id: int) -> int:
    """보고 기간 안인데 고객사가 AI 후보(△)뿐인 법령 수 (12-03 KHW 요청, 12-08 고객사 기준으로).
    말없이 메일에서 빠지지 않게 검토 필요처럼 막는다. 관련 고객사가 없는 법령은 막지 않는다."""
    from app.b1_select.law import customers as law_customers

    run = local_db.get_run(run_id)
    if run is None:
        return 0
    customers = law_customers.load_customers()
    return sum(
        1
        for law in notices.live_laws(run_id)
        if in_period(law, run.period_start, run.period_end)
        and law_customers.state(run_id, law, customers) == Label.review_needed
    )


def review_left_message(n: int, laws: int = 0) -> str:
    """b2 #89 잠금 안내가 detail을 그대로 보여 준다."""
    parts = []
    if n:
        parts.append(f"자료 선별에 '검토 필요' {n}건")
    if laws:
        parts.append(f"법령 {laws}건 고객사 확인 전")
    return (
        f"{' · '.join(parts)}이 남아 있습니다. "
        "검토 필요는 관련/무관으로 정하고, 법령은 △ 고객사 후보를 넣거나 제외한 뒤에 "
        "메일 탭으로 넘어갑니다."
    )


@router.get("/runs/{run_id}/result", response_model=WeeklySelection)
def get_result(run_id: int) -> WeeklySelection:
    """검토 필요 항목이나 기간 안 확인 전 법령이 남아 있으면 409. 모두 정해야 b2가 읽을 수 있다."""
    from app.b1_select import closed
    from app.b1_select.match.customers import load_error

    why = load_error()
    # 고객사 목록 없이 만들면 법령·항목 고객사가 비어 메일에서 빠진다 (12-09).
    # 마감한 주는 다시 판단하지 않아 목록이 필요 없다 (12-10, closed.py)
    if why and not closed.is_closed(run_id):
        raise HTTPException(status_code=503, detail=why)
    from app.b1_select.match import customer_sync

    customer_sync.check()  # 화주 목록이 바뀌었으면 열린 주를 먼저 다시 판단 (12-12 KHS)
    try:
        result = build(run_id)
    except KeyError as e:
        raise HTTPException(status_code=404, detail="주간 실행을 찾을 수 없습니다.") from e
    left, laws = review_left(run_id), laws_unconfirmed(run_id)
    if left or laws:
        raise HTTPException(status_code=409, detail=review_left_message(left, laws))
    return result
