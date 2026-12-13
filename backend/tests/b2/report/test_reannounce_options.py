"""B2-01 재안내 고르기 목록 (b1 재안내 후보 #165 → 과거 메일 모양 글)."""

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
    # 원문 링크는 # 제목 글자에 건다 (12/8 미팅: "출처" 두 글자 대신)
    assert lines[0] == (
        "# [「식품등의 표시기준」 일부개정 (제2026-10호 · 공포·고시 2026.06.30. · "
        "시행 2026.12.31.)](https://www.law.go.kr/x)"
    )
    assert lines[1:3] == ["1. 대상 제품: 확인 필요", "2. 조건 및 방법: 확인 필요"]
    assert lines[3] == "==# 요약 : 최종 제품에 유전자변형 DNA가 남아 있지 않아도 표시해야 한다.=="
    assert len(lines) == 4 and "출처:" not in opt.text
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
    assert opt.text.splitlines()[0].endswith(") (출처 확인 필요)") and not opt.ai_used


def test_report_puts_intro_once() -> None:
    """보고서 안내 문장은 render()가 한 번만 붙이고, 고른 글은 그 아래에 들어간다."""
    body = render([], reannounce_option(RAW).text)
    assert body.count("재안내드립니다") == 1
    assert body.splitlines()[0] == (
        "   이번주는 법령 행정예고/개정 사항이 없어, 이전에 안내드린 「식품등의 표시기준」의 "
        "개정사항에 대하여 재안내드립니다."
    )
    assert body.splitlines()[1].startswith("   # [「식품등의 표시기준」")


def test_intro_names_every_picked_law() -> None:
    """법령 두 개를 고르면 첫 문장에 두 이름을 모두 쓴다 (과거 메일 10번 문장)."""
    other = reannounce_option({**RAW, "law_name": "가상 고시"}).text
    first = render([], reannounce_option(RAW).text + "\n\n" + other).splitlines()[0]
    assert "이전에 안내드린 「식품등의 표시기준」, 「가상 고시」의 개정사항에 대하여" in first


def _candidate(raw: dict[str, Any], when: str, last: str, how: str) -> dict[str, Any]:
    """b1 GET /law/reannounce/candidates 한 줄 (#165): {item, when, last_announced, how}."""
    return {"item": raw, "when": when, "last_announced": last, "how": how}


def test_options_api(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """고르기 목록은 b1 재안내 후보를 읽고, 후보 정보(when·last_announced·how)를 붙인다."""
    row = _candidate(RAW, "곧 시행", "2026년 11월 4주차", "과거 메일")
    monkeypatch.setattr(router, "load_reannounce_candidates", lambda *_a, **_k: [row])
    res = client.get("/api/b2/runs/1/report/reannounce/options", headers=auth_headers)
    assert res.status_code == 200
    [opt] = res.json()
    assert opt["law_id"] == "law:1" and opt["text"].startswith("# [「식품등의 표시기준」")
    assert (opt["when"], opt["last_announced"], opt["how"]) == (
        "곧 시행",
        "2026년 11월 4주차",
        "과거 메일",
    )
    # 후보 정보는 화면 표시용이라 메일에 들어갈 글에는 없다
    assert "곧 시행" not in opt["text"] and "과거 메일" not in opt["text"]


def test_options_keep_b1_order(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """정렬은 b1이 해서 준다 → b2는 순서를 바꾸지 않는다 (시행일이 늦은 것이 먼저 와도 그대로)."""
    later = {**RAW, "law_id": "law:2", "effective_at": "2027-03-01"}
    earlier = {**RAW, "law_id": "law:3", "effective_at": "2026-07-01"}
    rows = [
        _candidate(later, "곧 시행", "2026년 12월 1주차", "새 법령"),
        _candidate(earlier, "이미 시행", "2026년 9월 2주차", "재안내"),
    ]
    monkeypatch.setattr(router, "load_reannounce_candidates", lambda *_a, **_k: rows)
    res = client.get("/api/b2/runs/1/report/reannounce/options", headers=auth_headers)
    assert [o["law_id"] for o in res.json()] == ["law:2", "law:3"]


def test_undated_candidate_is_listed(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """시행일 없는 후보(b1 '시행일 확인 필요')도 깨지지 않고 목록에 나온다."""
    undated = {**RAW, "law_id": "law:4", "effective_at": None}
    row = _candidate(undated, "시행일 확인 필요", "2026년 10월 4주차", "새 법령")
    monkeypatch.setattr(router, "load_reannounce_candidates", lambda *_a, **_k: [row])
    res = client.get("/api/b2/runs/1/report/reannounce/options", headers=auth_headers)
    assert res.status_code == 200
    [opt] = res.json()
    assert opt["when"] == "시행일 확인 필요" and opt["effective_at"] is None


def test_options_api_b1_error(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_a: object, **_k: object) -> list[dict[str, Any]]:
        raise B1Unavailable("b1 결과를 읽지 못했습니다")

    monkeypatch.setattr(router, "load_reannounce_candidates", fail)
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


def test_law_b1_found_without_dates_is_not_flagged_stale() -> None:
    """b1이 어디서도 못 찾은 법령(#166 "text:…")은 날짜 없이 온다. 법령명이 같으면 경고하지 않는다.

    (12/11 #166 리뷰: 제목 줄 전체로 비교하면 날짜가 달라 "허용 목록에 없는"으로 잘못 떴다)
    """
    from datetime import date

    from app.b2_mail.report.section2_law import check_lines

    saved = (
        "# [「가상 고시」 일부개정 (공포·고시 2026.03.02. · 시행 2026.12.01.)]"
        "(https://example.org/x)\n1. 대상 제품: 가상 제품"
    )
    b1_row = {
        "law_id": "text:가상고시",
        "law_name": "가상 고시",
        "source_url": "https://example.org/x",
    }
    head = reannounce_option(b1_row).text.splitlines()[0]
    period = (date(2026, 11, 30), date(2026, 12, 6))
    lines = check_lines([], period, saved, allowed_heads={head})
    assert not any("허용 목록에 없는" in ln for ln in lines)
    # 다른 법령만 허용돼 있으면 여전히 경고한다
    other = reannounce_option({**b1_row, "law_name": "다른 고시"}).text.splitlines()[0]
    lines = check_lines([], period, saved, allowed_heads={other})
    assert any("허용 목록에 없는" in ln for ln in lines)


def test_old_saved_text_moves_source_to_heading() -> None:
    """12/8 전에 저장한 재안내 글("출처:" 줄 따로)도 메일에는 # 제목 링크로 나간다 (12/8 미팅)."""
    from app.b2_mail.report.section2_law import link_heads

    old = (
        "# 「가상 고시」 일부개정 (제2026-1호 · 공포·고시 2026.12.04. · 시행 2026.12.04.)\n"
        "1. 대상 제품: 확인 필요\n"
        "==# 요약 : 가상 요지==\n"
        "출처: https://example.com/law/1\n"
        "\n"
        "# 「가상 법률」 일부개정 (1 · 공포·고시 2026.05.26. · 시행 2026.11.27.)\n"
        "출처: 확인 필요"
    )
    new = link_heads(old).splitlines()
    assert new[0] == (
        "# [「가상 고시」 일부개정 (제2026-1호 · 공포·고시 2026.12.04. · 시행 2026.12.04.)]"
        "(https://example.com/law/1)"
    )
    assert "출처:" not in "\n".join(new)
    assert new[-1].endswith("시행 2026.11.27.) (출처 확인 필요)")
    # 이미 새 모양인 글·법령 밖 직접 쓴 출처 줄은 그대로
    assert link_heads("\n".join(new)) == "\n".join(new)
    assert link_heads("직접 쓴 글\n출처: https://example.com/x") == (
        "직접 쓴 글\n출처: https://example.com/x"
    )
    assert "](https://example.com/law/1)" in render([], old)


def test_target_and_conditions_from_b1() -> None:
    """b1이 준 대상 제품·고객사 지침을 그대로 쓴다 (12/10). 이어 붙은 "- " 항목은 줄로 나눈다."""
    from app.b2_mail.report.section2_law import reannounce_option

    text = reannounce_option(
        {
            "law_id": "law:1",
            "law_name": "가상 고시",
            "target_products": "위스키, 브랜디",
            "conditions": "- 신청서를 새 서식으로 낼 것. - 수수료는 민원 방식에 따라 다름.",
        }
    ).text.splitlines()
    assert text[1] == "1. 대상 제품: 위스키, 브랜디"
    assert text[2:5] == [
        "2. 조건 및 방법:",
        "  - 신청서를 새 서식으로 낼 것.",
        "  - 수수료는 민원 방식에 따라 다름.",
    ]


def test_single_condition_stays_on_one_line() -> None:
    from app.b2_mail.report.section2_law import reannounce_option

    text = reannounce_option(
        {"law_id": "law:2", "law_name": "가상 고시", "conditions": "표시를 고칠 것."}
    ).text
    assert "1. 대상 제품: 확인 필요" in text
    assert "2. 조건 및 방법: 표시를 고칠 것." in text
