"""메일이 지금 자료와 맞는지 (KHS, 12/11 HS: 2·3·4번 탭 연결).

메일 초안을 만들 때(보고서 자동 생성 [메일 한 번에 만들기]·보고서·메일 탭 [메일 만들기] 둘 다
ai_polish.polish를 거친다) 그때 쓴 자료의 지문을 보고서 저장 칸 `drafts_basis`에 남긴다.
나중에 자료 선별(관련/무관·고객사·추출 칸·법령)이나 재안내·팁·섹션 순서가 바뀌면 지문이 달라지고,
화면은 "자료가 바뀌었어요. 메일을 다시 만들어 주세요"를 띄운다. 다시 만들기는 사람이 버튼으로 한다
(12/11 HS 결정: 저절로 다시 만들지 않음).
"""

import hashlib
import json
from typing import Any

from pydantic import BaseModel

from app.core.schema import WeeklySelection

BASIS = "drafts_basis"  # 보고서 저장 칸
# 메일 내용에 들어가는 저장 칸 (보고서·메일 탭에서 고치는 값)
REPORT_KEYS = ("reannounce", "tip", "section_order", "section_dropped", "auto_reannounce_keep")


class Freshness(BaseModel):
    has_drafts: bool
    stale: bool  # 메일을 만든 뒤 자료가 바뀜
    message: str
    # 자료 선별에 정할 것(검토 필요·법령 고객사 확인 전)이 남아 메일을 다시 못 만듦 (12/12).
    # 화면은 [메일 다시 만들기]를 숨기고 자료 선별 탭으로 안내한다.
    blocked: bool = False


def fingerprint(ws: WeeklySelection, saved: dict[str, Any]) -> str:
    data = {
        "ws": ws.model_dump(mode="json"),
        "report": {k: saved.get(k) for k in REPORT_KEYS},
    }
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def remember(run_id: int, ws: WeeklySelection) -> None:
    """메일을 만든 직후 부른다: 지금 자료의 지문을 남긴다."""
    from app.core.storage import repo

    saved = repo.get_report(run_id) or {}
    saved[BASIS] = fingerprint(ws, saved)
    repo.save_report(run_id, saved)


def check(run_id: int, token: str | None, source_mode: str = "api") -> Freshness:
    from app.b2_mail.input import B1Unavailable, load_selection
    from app.core.storage import repo

    has = bool(repo.list_drafts(run_id))
    saved = repo.get_report(run_id) or {}
    if not has:
        return Freshness(has_drafts=False, stale=False, message="")
    if not saved.get(BASIS):
        # 지문을 남기기 전(12/11 이전 코드)에 만든 메일: 바뀌었는지 알 수 없으니 다시 만들게 한다
        return Freshness(
            has_drafts=True,
            stale=True,
            message=(
                "이 메일은 바뀜 확인 기능이 생기기 전에 만들었어요. "
                "[메일 다시 만들기]를 한 번 눌러 주세요."
            ),
        )
    try:
        ws = load_selection(run_id, token, source_mode)
    except B1Unavailable as e:
        # 검토 필요가 다시 생겼거나 b1을 못 읽으면 메일과 자료가 다르다고 본다
        return Freshness(has_drafts=True, stale=True, message=str(e), blocked=True)
    if fingerprint(ws, saved) == saved.get(BASIS):
        return Freshness(has_drafts=True, stale=False, message="")
    return Freshness(
        has_drafts=True,
        stale=True,
        message="메일을 만든 뒤 자료가 바뀌었어요. [메일 다시 만들기]를 눌러야 메일에 들어가요.",
    )
