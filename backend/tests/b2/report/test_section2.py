"""B2-01 섹션 2 법령 개정: 항목 칸 / final 우선 / 해당 없음·재안내 / 확인 목록 (가상 샘플)."""

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.b2_mail.input import load_selection
from app.b2_mail.report import section2_law as s2
from app.core.schema import (
    Category,
    Crosscheck,
    Label,
    LawChange,
    RawItem,
    SelectedItem,
    Selection,
    Source,
)


def _sample() -> tuple[list[LawChange], tuple[date, date]]:
    ws = load_selection(0, None, "sample")
    return ws.law_changes, (ws.period_start, ws.period_end)


def _check(changes: list[LawChange], period: tuple[date, date], re: str | None = None) -> str:
    return "\n".join(s2.check_lines(changes, period, re))


def test_item_has_all_fields_from_input() -> None:
    changes, _ = _sample()
    text = s2.render(changes)
    # 과거 메일 모양: 소개 문장 → "# 「고시명」 …" 제목 줄 → 내용 (12/5 대조)
    assert text.startswith("   주간 검역 관련 법령의 개정 소식을 안내 드립니다.\n\n   # ")
    # 원문 링크는 # 제목 글자에 건다 (12/8 미팅: 따로 "출처:" 줄 없음)
    assert (
        "   # [「[가상] 수입식품등 검사 관련 고시」 일부개정 "
        "(가상 제2026-00호 · 공포·고시 2026.11.10. · 시행 2026.11.17.)]"
        "(https://example.com/sample/law/1)"
    ) in text
    assert (
        "주요 개정 조항" not in text and "제0조(검사 방법)" not in text
    )  # 조문 원문은 메일에 없음
    assert "   관련 식품유형: 소스, 과자" in text
    assert "출처:" not in text


def test_multiline_summary_and_articles_stay_indented() -> None:
    """[확인]한 AI 요지가 여러 줄이어도 둘째 줄부터 맨 앞에 붙지 않는다 (12/3 #91)."""
    changes, _ = _sample()
    changes[0].final_summary = "- 첫째 바뀜\n\n- 둘째 바뀜\n- 셋째 할 일"
    changes[0].articles = "제1조 개정\n제2조 신설"
    text = s2.render(changes)
    assert (
        "   주요 내용:\n     - 첫째 바뀜\n     - 둘째 바뀜\n     - 셋째 할 일\n   관련 식품유형:"
    ) in text
    assert "제1조 개정" not in text  # 조문 원문은 메일에 넣지 않는다 (12/5)
    body_lines = [ln for ln in text.splitlines() if ln.strip()]
    assert all(ln.startswith("   ") for ln in body_lines)  # 맨 앞에 붙은 줄이 없다

    from app.b2_mail.send.mail_html import to_html

    assert "&nbsp;" * 5 + "- 둘째 바뀜<br>" in to_html(text)  # 복사·미리보기에서도 들여쓰기 유지


def test_final_summary_first_and_unconfirmed_listed() -> None:
    changes, period = _sample()
    assert "주요 내용: [가상] 정밀검사 대상 품목을 넓히는 내용" in s2.render(changes)
    assert "요약을 담당자가 아직 확인하지 않은 개정" in _check(changes, period)

    changes[0].final_summary = "담당자 수정 요약"
    # 기간 밖 = 공포·고시일 기준 (12/10). 샘플 공포일(11/10)은 보고 기간 전이라 이번 주로 옮긴다
    changes[0].promulgated_at = period[0]
    assert "주요 내용: 담당자 수정 요약" in s2.render(changes)
    assert s2.check_lines(changes, period, None) == []  # 확인할 것이 없으면 비어 있다


def test_blank_fields_and_window_and_mismatch() -> None:
    _, period = _sample()
    c = LawChange(id="law:x", crosscheck=Crosscheck.api_only, final_summary="요약")
    text = s2.render([c])
    assert "# 「확인 필요」 확인 필요 (확인 필요 · 공포·고시 확인 필요 · 시행 확인 필요)" in text
    check = _check([c], period)
    assert "대조 불일치 (1건)" in check
    # 공포일·시행일이 둘 다 없으면 b1처럼 이번 주로 본다 (12/10)
    assert "보고 기간 밖인 개정" not in check

    future = LawChange(id="law:y", effective_at=date(2027, 1, 1), final_summary="요약")
    assert "보고 기간 밖인 개정 (재안내 후보) (1건)" in _check([future], period)
    # 시행일이 멀어도 이번 주에 공포됐으면 기간 안 (#127 뒤 어긋남 고침)
    new = LawChange(
        id="law:z", promulgated_at=period[0], effective_at=date(2027, 1, 1), final_summary="요약"
    )
    assert "보고 기간 밖인 개정" not in _check([new], period)


def test_empty_week_and_reannounce() -> None:
    _, period = _sample()
    assert s2.render([]) == ""  # 개정도 재안내도 없으면 섹션을 뺀다
    assert "재안내 글을 입력해 주세요" in _check([], period)

    text = s2.render([], reannounce="「가상 고시」 재안내 내용\n출처: 링크")
    # 직접 쓴 글(고르기 법령 없음)이면 과거 메일 4번 문장
    assert text.startswith(
        "   이번 주는 관련 법령의 개정이 없어, 이전에 안내드린 중요한 내용을 재안내드립니다."
    )
    assert "   「가상 고시」 재안내 내용\n   출처: 링크" in text
    assert _check([], period, "재안내 글") == ""


def test_reannounce_goes_below_new_changes() -> None:
    """새 개정이 있는 주에도 재안내 글을 넣을 수 있다. 개정 목록 아래에 후순위로 붙는다."""
    changes, _ = _sample()
    text = s2.render(changes, reannounce="「가상 고시」 재안내 내용\n출처: 링크")
    law_at = text.index(changes[0].law_name)
    again_at = text.index("   ■ 이전에 안내드린 개정 사항도 다시 안내드립니다.")
    assert law_at < again_at < text.index("   「가상 고시」 재안내 내용\n   출처: 링크")
    # 새 개정이 있으니 '개정이 없어' 안내 문장은 쓰지 않는다
    assert "새로 시행된 관련 법령 개정 사항이 없어" not in text
    assert s2.render(changes) == s2.render(changes, None)  # 재안내 없으면 그대로


def test_reannounce_saved_and_used_in_report(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    res = client.put(
        f"/api/b2/runs/{run_id}/report/reannounce", json={"text": "재안내 테스트 글"}, headers=h
    )
    assert res.status_code == 200, res.text
    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h).json()
    # 샘플에는 새 개정이 있다: 재안내 글은 개정 목록 아래에 후순위로 들어간다
    assert "재안내 테스트 글" in rep["text"]
    assert rep["text"].index("이전에 안내드린 개정 사항도") < rep["text"].index("재안내 테스트 글")


def test_reannounce_can_be_read_back(client: TestClient, auth_headers: dict[str, str]) -> None:
    """화면이 다시 열려도 저장한 재안내 글을 글상자에 채울 수 있다. 빼면 None."""
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    url = f"/api/b2/runs/{run_id}/report/reannounce"
    assert client.get(url, headers=h).json() == {"text": None}
    client.put(url, json={"text": "재안내 테스트 글"}, headers=h)
    assert client.get(url, headers=h).json() == {"text": "재안내 테스트 글"}
    client.put(url, json={"text": None}, headers=h)
    assert client.get(url, headers=h).json() == {"text": None}


def _board_item(item_id: str, title: str, label: Label) -> SelectedItem:
    return SelectedItem(
        raw=RawItem(
            id=item_id,
            run_id=1,
            source=Source.impfood_law_policy,
            title=title,
            body="",
            posted_at=date(2026, 11, 19),
            url=f"https://example.com/{item_id}",
            collected_at=datetime(2026, 11, 20, 9, 0),
        ),
        selection=Selection(item_id=item_id, ai_label=label, ai_category=Category.law_change),
    )


def test_board_law_news_not_in_law_list_is_listed() -> None:
    """게시판 법령 소식: 법령 목록에 같은 이름이 없으면 확인 목록에, 있으면 빼고, 메일 글엔 없음."""
    changes, period = _sample()  # 법령 목록: 「[가상] 수입식품등 검사 관련 고시」
    board = [
        _board_item("b1", "[가상] 「가상 표시기준」 일부개정 안내", Label.relevant),
        _board_item("b2", "[가상] 「[가상] 수입식품등 검사 관련 고시」 개정 안내", Label.relevant),
        _board_item("b3", "[가상] 법령 이름 없는 정책 소식", Label.review_needed),
    ]
    check = "\n".join(s2.check_lines(changes, period, None, board, {}))
    assert "게시판 소식 · 법령 개정 목록에 없음" in check and "(2건)" in check
    assert "「가상 표시기준」 일부개정 안내 / 선별: 관련 / 관련 고객사 후보: 없음" in check
    assert "법령 이름 없는 정책 소식 / 선별: 검토 필요" in check
    assert "b2" not in check  # 같은 법령이 이미 법령 목록에 있다
    assert "가상 표시기준" not in s2.render(changes)


def test_board_law_news_in_report_check_only(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.b2_mail.report import service

    ws = load_selection(0, None, "sample")
    ws.items.append(_board_item("b1", "[가상] 「가상 표시기준」 일부개정 안내", Label.relevant))
    ws.items.append(_board_item("b9", "[가상] 「가상 화장품 기준」 개정", Label.irrelevant))
    monkeypatch.setattr(service, "load_selection", lambda *_a, **_k: ws)
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    out, _ = service.build(run_id, None, "sample")
    assert "가상 표시기준" in out.check and "가상 표시기준" not in out.text
    assert "가상 화장품 기준" not in out.check  # '무관'은 보여 주지 않는다


def test_missing_lines_in_reannounce() -> None:
    """12/9 KHW: 재안내 글에 '확인 필요'가 남으면 보고서 확인 상자에 법령마다 알린다."""
    from app.b2_mail.report.section2_law import missing_lines

    text = (
        "# [「가상 표시기준」 일부개정 (2026-1 · 공포·고시 2026.12.04. · 시행 2026.12.04.)](https://x)\n"
        "1. 대상 제품: 확인 필요\n"
        "2. 조건: 확인 필요\n"
        "# 요약 :\n"
        "- 내용"
    )
    got = missing_lines([], text)
    assert len(got) == 1
    assert "「가상 표시기준」" in got[0] and "대상 제품 · 조건" in got[0]
    assert (
        missing_lines(
            [],
            "# [「가상」 일부개정 (1 · 공포·고시 2026.12.04. · 시행 2026.12.04.)](u)\n"
            "1. 대상 제품: 과자",
        )
        == []
    )


def test_order_new_latest_notice_first() -> None:
    """① 최근 공지 먼저: 공포·고시일(없으면 시행일) 늦은 순, 날짜 없으면 맨 뒤 (12/8 미팅)."""
    old = LawChange(id="law:old", promulgated_at=date(2026, 12, 1))
    eff = LawChange(id="law:eff", effective_at=date(2026, 12, 3))  # 공포일 없음 → 시행일로
    new = LawChange(id="law:new", promulgated_at=date(2026, 12, 4), effective_at=date(2027, 1, 1))
    none = LawChange(id="law:none")
    assert [c.id for c in s2.order_new([none, old, new, eff])] == [
        "law:new",
        "law:eff",
        "law:old",
        "law:none",
    ]


def test_order_options_soon_first() -> None:
    """② 곧 시행 먼저: 시행 전은 가까운 순 → 이미 시행은 최근 순 → 시행일 모름 (12/8 미팅)."""

    def opt(law_id: str, eff: str | None) -> s2.ReannounceOption:
        return s2.ReannounceOption(
            law_id=law_id,
            title=law_id,
            text=law_id,
            articles=None,
            ai_used=False,
            source_url=None,
            effective_at=eff,
        )

    opts = [
        opt("past_old", "2026-10-01"),
        opt("far", "2027.03.01."),
        opt("unknown", None),
        opt("soon", "2026-12-15"),
        opt("past_new", "2026-12-01"),
        opt("today", "2026-12-10"),
    ]
    got = [o.law_id for o in s2.order_options(opts, date(2026, 12, 10))]
    assert got == ["today", "soon", "far", "past_new", "past_old", "unknown"]


def test_staff_law_who_lines() -> None:
    """담당자용 요약: 법령마다 관련화주 줄 (SAMC 12/10). 고객사 메일(who 없음)에는 안 붙는다."""
    a = LawChange(id="law:a", law_name="가 고시", promulgated_at=date(2026, 12, 4))
    b = LawChange(id="law:b", law_name="나 고시", promulgated_at=date(2026, 12, 3))
    c = LawChange(id="law:c", law_name="다 고시", promulgated_at=date(2026, 12, 2))
    again = (
        "# 「라 고시」 일부개정 (제1호 · 공포·고시 2026.11.01. · 시행 2026.12.20.)\n"
        "1. 대상 제품: 과자\n\n"
        "# 「마 고시」 일부개정 (제2호 · 공포·고시 2026.11.02. · 시행 2026.12.21.)\n"
        "1. 대상 제품: 차"
    )
    who = s2.LawWho(
        law_customers={"law:a": ["C001", "C002"], "law:b": [], "law:d": ["C002"]},
        names={"C001": "A사", "C002": "B사"},
        reannounce_ids={"라 고시": "law:d"},
    )
    t = s2._text()
    text = s2.render([a, b, c], again, who)
    assert f"{t['law_customers']}: A사, B사" in text  # 고른 고객사
    assert f"{t['law_customers']}: {t['law_no_customer']}" in text  # 고른 곳 없음
    assert text.count(t["law_customer_unknown"]) == 2  # 법령 카드에 없음 (다 고시, 마 고시)
    # 재안내 덩어리 끝(빈 줄 앞)에 붙는다
    assert f"1. 대상 제품: 과자\n   {t['law_customers']}: B사\n" in text
    assert t["law_customers"] not in s2.render([a, b, c], again)  # 고객사 메일 모양
