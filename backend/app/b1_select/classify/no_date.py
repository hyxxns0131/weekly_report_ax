"""B1-08 게시일 없는 자동 수집 자료 → 검토 필요 (12-07 KHW 요청).

게시일을 못 읽은 자료는 수집 기간 확인을 거치지 못해 다른 주 글이 섞일 수 있다.
빼면 누락이 생기므로(AGENTS.md 원칙 4) 넣되, 규칙이 '관련'으로 본 것만 '검토 필요'로 내린다.
무관·검토 필요는 그대로 둔다. 담당자가 직접 올린 자료(수동 업로드·메일 공문)는 일부러 넣은
것이라 보지 않는다.
"""

from datetime import date

from app.core.schema import Label

REASON = "게시일 확인 못 함 → 수집 기간 확인 필요"
STAFF_SOURCES = {"manual", "gmail_inbox"}


def applies(label: Label, source: str | None, posted_at: date | None) -> bool:
    return label == Label.relevant and posted_at is None and source not in STAFF_SOURCES
