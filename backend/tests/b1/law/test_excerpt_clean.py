"""B1-13 법령 글 정리 (12-03 KHW 피드백): 법제처 화면 안내문, 발췌 끝의 닫히지 않은 괄호 조각."""

import pytest

from app.b1_select.law.summarize import EXCERPT_MARK, cut_excerpt, summarize, tidy_excerpt
from app.b1_select.result import clean_articles

NOTICE = (
    '「식품의 기준 및 규격」의 자세한 내용은 상단 메뉴 "<img id="1"></img>" 버튼을 이용하십시오.'
)


def test_screen_notice_removed() -> None:
    assert clean_articles(f"제1조 개정\n{NOTICE}\n부칙") == "제1조 개정\n부칙"


def test_only_screen_notice_becomes_none() -> None:
    assert clean_articles(NOTICE) is None  # 화면에서 "확인 필요"


def test_cut_at_sentence_end() -> None:
    first = "가상 원료의 기준을 개선함. " * 12
    tail = "나. 곰팡이독소 기준 개정 [안 제2. 3. 5) (3) 가상 내용 " + "라" * 120
    out = cut_excerpt(first + tail)
    assert out.endswith("개선함." + EXCERPT_MARK)
    assert "[" not in out and "나." not in out  # 목록 번호 "나."는 문장 끝이 아님


def test_no_sentence_end_drops_open_bracket() -> None:
    text = "가" * 280 + " 기준 개정 [안 제2. 3. 5) (3) 이어지는 가상 내용 " + "나" * 50
    out = cut_excerpt(text)
    assert "[" not in out and "(3" not in out
    assert out.endswith(EXCERPT_MARK)


def test_tidy_old_excerpt() -> None:
    head = "가상 고시를 개정하고자 함 가. 옥수수의 곰팡이독소 기준 개정"
    old = head + " [안 제2. 3. 5) (3) " + EXCERPT_MARK
    assert tidy_excerpt(old) == head + EXCERPT_MARK
    kept = "짧은 원문 (괄호 닫힘)"
    assert tidy_excerpt(kept) == kept  # 잘리지 않은 글은 그대로


def test_short_reason_kept_whole() -> None:
    assert summarize("가상 고시를 개정함.") == "가상 고시를 개정함."


def test_law_list_screen_cleans_articles(monkeypatch: pytest.MonkeyPatch) -> None:
    """/law 화면 목록도 조문 안내문을 지운다. 저장값은 그대로 (12-03 KHW 피드백)."""
    from app.b1_select.law import router as law_router
    from app.core.schema import LawChange

    stored = LawChange(id="law:1", articles=f"제1조 개정\n{NOTICE}")
    monkeypatch.setattr(law_router.repo, "list_law", lambda run_id: [stored])
    monkeypatch.setattr(law_router.notices.local_db, "get_run", lambda run_id: None)
    out = law_router.list_law(1)
    assert out[0].articles == "제1조 개정"
    assert stored.articles is not None and "이용하십시오" in stored.articles
