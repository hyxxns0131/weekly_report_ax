"""B2-01 재안내 고르기 목록 (b1 #96 칸 값 → 과거 메일 모양 글)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b2_mail.input import B1Unavailable
from app.b2_mail.report import router
from app.b2_mail.report.section2_law import reannounce_option, render

RAW: dict[str, Any] = {
    "law_id": "law:1",
    "title": "「식품등의 표시기준」 일부개정 (시행 2026-12-31)",
    "law_name": "식품등의 표시기준",
    "change_type": "일부개정",
    "number": "제2026-10호",
    "promulgated_at": "2026-06-30",
    "effective_at": "2026-12-31",
    "articles": "제1조(목적) … 부칙 이 고시는 공포한 날부터 시행한다.",
    "summary": "최종 제품에 유전자변형 DNA가 남아 있지 않아도 표시해야 한다.",
    "ai_summary": "AI 발췌",
    "source_url": "https://www.law.go.kr/x",
    "text": "b1이 만든 글 (b2는 쓰지 않음)",
}


def test_form_follows_past_mail() -> None:
    opt = reannounce_option(RAW)
    lines = opt.text.splitlines()
    assert lines[0] == (
        "# 「식품등의 표시기준」 일부개정 (제2026-10호 · 공포·고시 2026.06.30. · 시행 2026.12.31.)"
    )
    assert lines[1:3] == ["1. 대상 제품: 확인 필요", "2. 조건: 확인 필요"]
    assert lines[3] == "==# 요약 : 최종 제품에 유전자변형 DNA가 남아 있지 않아도 표시해야 한다.=="
    assert lines[4] == "출처: https://www.law.go.kr/x"
    assert not opt.ai_used


def test_articles_not_in_mail_text() -> None:
    """조문 원문은 화면 [원문 보기]용으로만 넘기고 글에는 넣지 않는다."""
    opt = reannounce_option(RAW)
    assert "제1조" not in opt.text and opt.articles and "제1조" in opt.articles
    assert "b1이 만든 글" not in opt.text


def test_ai_summary_is_flagged() -> None:
    opt = reannounce_option({**RAW, "summary": None, "ai_summary": "- 첫째\n- 둘째"})
    assert opt.ai_used
    assert "==# 요약 :==\n  ==- 첫째==\n  ==- 둘째==" in opt.text


def test_missing_values_are_check_needed() -> None:
    opt = reannounce_option({"law_id": "law:2"})
    assert "「확인 필요」" in opt.text and "==# 요약 : 확인 필요==" in opt.text
    assert "출처: 확인 필요" in opt.text and not opt.ai_used


def test_report_puts_intro_once() -> None:
    """보고서 안내 문장은 render()가 한 번만 붙이고, 고른 글은 그 아래에 들어간다."""
    body = render([], reannounce_option(RAW).text)
    assert body.count("재안내드립니다") == 1
    assert body.splitlines()[0] == (
        "   이번주는 법령 행정예고/개정 사항이 없어, 이전에 안내드린 「식품등의 표시기준」의 "
        "개정사항에 대하여 재안내드립니다."
    )
    assert body.splitlines()[1].startswith("   # 「식품등의 표시기준」")


def test_intro_names_every_picked_law() -> None:
    """법령 두 개를 고르면 첫 문장에 두 이름을 모두 쓴다 (과거 메일 10번 문장)."""
    other = reannounce_option({**RAW, "law_name": "가상 고시"}).text
    first = render([], reannounce_option(RAW).text + "\n\n" + other).splitlines()[0]
    assert "이전에 안내드린 「식품등의 표시기준」, 「가상 고시」의 개정사항에 대하여" in first


def test_options_api(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(router, "load_reannounce", lambda *_a, **_k: [RAW])
    res = client.get("/api/b2/runs/1/report/reannounce/options", headers=auth_headers)
    assert res.status_code == 200
    [opt] = res.json()
    assert opt["law_id"] == "law:1" and opt["text"].startswith("# 「식품등의 표시기준」")


def test_options_api_b1_error(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_a: object, **_k: object) -> list[dict[str, Any]]:
        raise B1Unavailable("b1 결과를 읽지 못했습니다")

    monkeypatch.setattr(router, "load_reannounce", fail)
    res = client.get("/api/b2/runs/1/report/reannounce/options", headers=auth_headers)
    assert res.status_code == 502


def test_sample_source_has_no_options(client: TestClient, auth_headers: dict[str, str]) -> None:
    res = client.get("/api/b2/runs/1/report/reannounce/options?source=sample", headers=auth_headers)
    assert res.json() == []


def test_stale_law_in_check_list() -> None:
    """허용이 취소된 법령 글이 재안내 글에 남아 있으면 확인 목록에 한 줄."""
    from datetime import date

    from app.b2_mail.report.section2_law import check_lines

    text = reannounce_option(RAW).text
    period = (date(2026, 11, 30), date(2026, 12, 6))
    stale = check_lines([], period, text, allowed_heads=set())
    assert any("허용 목록에 없는" in ln for ln in stale)
    assert any("「식품등의 표시기준」" in ln for ln in stale)
    ok = check_lines([], period, text, allowed_heads={text.splitlines()[0]})
    assert not any("허용 목록에 없는" in ln for ln in ok)
    assert not any(
        "허용 목록에 없는" in ln for ln in check_lines([], period, text, allowed_heads=None)
    )


def test_old_dash_dates_are_not_flagged_stale() -> None:
    """#101 전에 저장한 재안내 글(날짜 "2026-12-31" 모양)도 허용된 법령이면 경고하지 않는다.

    (#101 리뷰 반영)
    """
    from datetime import date

    from app.b2_mail.report.section2_law import check_lines, same_day

    text = reannounce_option(RAW).text
    old = text.replace("2026.06.30.", "2026-06-30").replace("2026.12.31.", "2026-12-31")
    assert old != text and same_day(old.splitlines()[0]) == text.splitlines()[0]
    period = (date(2026, 11, 30), date(2026, 12, 6))
    lines = check_lines([], period, old, allowed_heads={text.splitlines()[0]})
    assert not any("허용 목록에 없는" in ln for ln in lines)
