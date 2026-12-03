"""B1-03 통관단계 검사지시 (정보마루 화면 읽기). 실제 사이트를 부르지 않는다.

HTML은 2026-12-01 화면 구조를 본뜬 짧은 조각이고, 회사·제품은 모두 가상이다.
"""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.b1_select.collect import impfood_site
from app.b1_select.collect.sources import impfood_inspection as M


def _list_item(sn: str, title: str, day: str) -> str:
    return (
        f'<dl><dd><dl><dt><a href="javascript:fnCntntsDetail(&#39;{sn}&#39;)">{title}</a></dt>'
        f'<dd>요약…</dd></dl><div><span class="reg_date" title="등록일">{day}</span>'
        "</div></dd></dl>"
    )


DETAIL_A = """<div class="board_body" style="white-space: pre-wrap;"><html><body>
해외 위해정보에 따라 다음과 같이 검사강화 합니다.<br><br>
<span>&nbsp;가. 가상국산 과실주 검사강화</span>
<p>&nbsp;○ 해외제조업소 : GASANG WINERY SRL (MD000000099)</p>
<p>&nbsp;○ 식품유형 : 과실주</p>
<p>&nbsp;○ 검사지시 : 원재료 확인 및 현장검사</p>
</body></html></div><ul class="board_view_paging"><li>이전글</li></ul>"""

DETAIL_B = """<div class="board_body"><html><body>
* 제조사 및 회수사 : GASANG FOODS INC.<br>
* 제품명 : 가상 카레 1kg<br>
○ 검사 항목 : 가상농약<br>
</body></html></div><ul class="board_view_paging"></ul>"""

PAGES = {
    "1": _list_item("2", "가상국산 과실주 검사지시", "2026-11-25")
    + _list_item("1", "가상국산 카레 검사 강화", "2026-11-23"),
    "2": _list_item("0", "가상국산 커피 검사강화", "2026-11-10"),
}


@pytest.fixture
def fake_site(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def get_html(path: str, params: dict[str, str] | None = None) -> str:
        p = params or {}
        calls.append(f"{path}?{p.get('page') or p.get('cntntsSn')}")
        if path == M.LIST_PATH:
            return PAGES.get(p["page"], "")
        return DETAIL_A if p["cntntsSn"] == "2" else DETAIL_B

    monkeypatch.setattr(impfood_site, "get_html", get_html)
    return calls


def test_parse_list_and_detail_fields() -> None:
    posts = M.parse_list(PAGES["1"])
    assert [(p.key, p.title, p.posted_at) for p in posts] == [
        ("2", "가상국산 과실주 검사지시", date(2026, 11, 25)),
        ("1", "가상국산 카레 검사 강화", date(2026, 11, 23)),
    ]
    text = M.parse_detail(DETAIL_A)
    assert "이전글" not in text
    assert M.fields_of("가상국산 과실주 검사지시", text) == {
        "제조/수출회사": "GASANG WINERY SRL",  # 업소 코드는 뺀다
        "식품유형": "과실주",
        "검사항목": "원재료 확인 및 현장검사",
        "제조국가": "가상국",
    }


def test_other_format_and_title_food_type() -> None:
    """ "* 제조사 및 회수사", 띄어쓴 "검사 항목", 식품유형이 없으면 제목의 품목."""
    f = M.fields_of("가상국산 카레 검사 강화", M.parse_detail(DETAIL_B))
    assert f["제조/수출회사"] == "GASANG FOODS INC."
    assert f["제품명"] == "가상 카레 1kg"
    assert f["검사항목"] == "가상농약"
    assert f["식품유형"] == "카레"


def test_collect_period_and_stop_paging(fake_site: list[str]) -> None:
    r = M.collect(1, date(2026, 11, 23), date(2026, 11, 29), {"mode": "auto"})
    assert r.status == "ok" and len(r.items) == 2
    item = r.items[0]
    assert item.id == "impfood_inspection:2"
    assert item.url == f"{impfood_site.BASE}{M.DETAIL_PATH}?cntntsSn=2"
    assert "제조국가: 가상국" in item.body and "식품유형: 과실주" in item.body
    # 1쪽 맨 아래 글이 기간 안이라 2쪽까지 보고, 2쪽 글이 기간 밖이라 멈춘다
    assert fake_site == [
        f"{M.LIST_PATH}?1",
        f"{M.LIST_PATH}?2",
        f"{M.DETAIL_PATH}?2",
        f"{M.DETAIL_PATH}?1",
    ]


def test_empty_week_vs_broken_page(fake_site: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    r = M.collect(1, date(2026, 12, 7), date(2026, 12, 13), {"mode": "auto"})
    assert r.status == "ok" and r.items == []
    assert "새 글 없음" in r.message and "2026-11-25" in r.message
    monkeypatch.setattr(impfood_site, "get_html", lambda path, params=None: "<html></html>")
    broken = M.collect(1, date(2026, 11, 23), date(2026, 11, 29), {"mode": "auto"})
    assert broken.status == "failed" and "구조 변경" in broken.message


def test_one_detail_failure_keeps_others(
    fake_site: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """상세 글 하나를 못 읽어도 나머지는 남기고, 못 읽은 글을 알린다 (PM 리뷰)."""
    from app.b1_select.collect import web

    ok_get = impfood_site.get_html

    def flaky(path: str, params: dict[str, str] | None = None) -> str:
        if path == M.DETAIL_PATH and (params or {}).get("cntntsSn") == "1":
            raise web.CollectHttpError("요청 실패: 가상 시간 초과")
        return ok_get(path, params)

    monkeypatch.setattr(impfood_site, "get_html", flaky)
    r = M.collect(1, date(2026, 11, 23), date(2026, 11, 29), {"mode": "auto"})
    assert r.status == "ok" and [i.id for i in r.items] == ["impfood_inspection:2"]
    assert "상세 못 읽음 1건: 가상국산 카레 검사 강화" in r.message


def test_more_pages_note(monkeypatch: pytest.MonkeyPatch) -> None:
    """MAX_PAGES쪽 맨 아래 글도 기간 안이면 "더 있을 수 있음"을 남긴다 (PM 리뷰)."""
    monkeypatch.setattr(
        impfood_site,
        "get_html",
        lambda path, params=None: (
            _list_item(str(params["page"]), "가상국산 차 검사강화", "2026-11-25")
            if path == M.LIST_PATH
            else DETAIL_A
        ),
    )
    r = M.collect(1, date(2026, 11, 23), date(2026, 11, 29), {"mode": "auto"})
    assert len(r.items) == impfood_site.MAX_PAGES
    assert impfood_site.MORE_NOTE in r.message


def test_pummok_label_needs_exact_name() -> None:
    """ "품목제조보고번호" 같은 칸은 식품유형이 아니다. "품 목"·"대상 품목"만 (PM 리뷰)."""
    text = "○ 품목제조보고번호 : 12345\n○ 대상 품목 : 가상 원두(씨앗, 건조)"
    assert M.fields_of("가상 글", text)["식품유형"] == "가상 원두(씨앗, 건조)"
    assert "식품유형" not in M.fields_of("가상 글", "○ 품목제조보고번호 : 12345")


# ── 검사기간 (12-03 KHW 요청) ── 모양은 2026-12-03 정보마루 실제 글을 본떴고 내용은 가상이다.


def test_period_full_dates() -> None:
    assert M.parse_period("2026.11.23.~2026.12.31.(접수일 기준)") == (
        date(2026, 11, 23),
        date(2026, 12, 31),
    )


def test_period_end_year_omitted() -> None:
    assert M.parse_period("2026. 11. 9. ~ 11. 20.(접수일 기준 10일)") == (
        date(2026, 11, 9),
        date(2026, 11, 20),
    )


def test_period_crosses_year_and_until_release() -> None:
    assert M.parse_period("12. 20. ~ 1. 10.", 2026) == (date(2026, 12, 20), date(2027, 1, 10))
    assert M.parse_period("2026. 11. 9. ~ 별도 해제 시까지") == (date(2026, 11, 9), None)
    assert M.parse_period("별도 해제 시까지") == (None, None)


def test_period_fields_from_detail() -> None:
    text = (
        "겨울철 가상 수산물 검사를 강화합니다.\n"
        "가. 검사기간 : 2026. 11. 9. ~ 11. 20.(접수일 기준)\n"
    )
    f = M.fields_of("겨울철 가상 수산물 검사강화", text, date(2026, 11, 5))
    assert f["검사기간"].startswith("2026. 11. 9.")
    assert (f["기간시작"], f["기간종료"]) == ("2026-11-09", "2026-11-20")


def test_period_without_label_and_missing() -> None:
    loose = "2026. 11. 9. ~ 11. 20. 접수 건부터 정밀검사"
    f = M.fields_of("가상 검사강화", loose, date(2026, 11, 5))
    assert (f["기간시작"], f["기간종료"]) == ("2026-11-09", "2026-11-20")
    g = M.fields_of("가상국산 과실주 검사지시", M.parse_detail(DETAIL_A))
    assert "기간시작" not in g and "기간종료" not in g  # 본문에 기간이 없으면 비워 둔다


def test_period_reaches_extracted(client: TestClient, auth_headers: dict[str, str]) -> None:
    """수집 칸(기간시작·기간종료) → 추출 period_start·period_end."""
    from app.b1_select.collect.base import rows_to_result
    from app.b1_select.extract.service import extract_item
    from app.core.storage import repo

    run_id = client.post(
        "/api/core/runs", json={"reference_date": "2026-11-25"}, headers=auth_headers
    ).json()["id"]
    text = "가. 검사기간 : 2026. 11. 23. ~ 12. 31.\n○ 식품유형 : 가상 수산물"
    row = {
        "title": "가상국산 수산물 검사강화",
        "posted_at": "2026-11-23",
        "key": "9",
        "body": text,
        "fields": M.fields_of("가상국산 수산물 검사강화", text, date(2026, 11, 23)),
    }
    res = rows_to_result(
        M.SOURCE_ID, [row], run_id, date(2026, 11, 17), date(2026, 11, 30), label="정보마루"
    )
    raw = res.items[0]
    repo.save_raw(raw)
    info = extract_item(raw)
    assert (info.period_start, info.period_end) == (date(2026, 11, 23), date(2026, 12, 31))
