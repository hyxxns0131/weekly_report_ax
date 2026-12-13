"""B1-04 정책소식 · B1-05 제개정고시·식약처 공고 (화면 읽기).

실제 사이트를 부르지 않는다. HTML은 2026-12-01 화면 구조를 본뜬 짧은 조각이고,
글 내용은 모두 가상이다.
"""

from datetime import date

import pytest

from app.b1_select.collect import impfood_site
from app.b1_select.collect.sources import impfood_law_policy as P
from app.b1_select.collect.sources import mfds_notice as N


def _item(sn: str, title: str, day: str) -> str:
    return (
        f'<dl><dt><a href="javascript:fnCntntsDetail(&#39;{sn}&#39;)">{title}</a></dt>'
        f'<div><span class="reg_date" title="등록일">{day}</span></div></dl>'
    )


def _detail(text: str) -> str:
    return (
        f'<div class="board_body" style="white-space: pre-wrap;">{text}'
        '<ul class="filelist file"><li>가상 첨부.hwpx</li></ul></div>'
        '<ul class="board_view_paging"><li>이전글</li></ul>'
    )


def test_law_policy_reads_board_and_detail(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, dict[str, str]]] = []

    def get_html(path: str, params: dict[str, str] | None = None) -> str:
        calls.append((path, dict(params or {})))
        if path == P.LIST_PATH:
            return _item("11", "가상 정책 알림", "2026-11-24") + _item("10", "옛 글", "2026-11-01")
        return _detail("1. 가상 정책 내용<br>2. 둘째 줄")

    monkeypatch.setattr(impfood_site, "get_html", get_html)
    r = P.collect(1, date(2026, 11, 23), date(2026, 11, 29), {"mode": "auto"})
    assert r.status == "ok" and [i.id for i in r.items] == ["impfood_law_policy:11"]
    item = r.items[0]
    assert "가상 정책 내용" in item.body and "가상 첨부.hwpx" in item.body
    assert "이전글" not in item.body
    # 상세는 게시판 번호까지 넣어야 본문이 나온다. 원문 링크도 같은 주소
    assert calls[1] == (P.DETAIL_PATH, P.detail_params("11"))
    assert item.url and "cntntsMngId=00032" in item.url and "cntntsSn=11" in item.url


def test_notice_reads_only_amendment_tab(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, str]] = []
    page = (
        '<li id="tab1">' + _item("1", "가상 고시 전문", "2026-11-25") + "</li>"
        '<li id="tab2">' + _item("2", "가상 기준 일부개정고시(제2026-1호)", "2026-11-23") + "</li>"
    )

    def get_html(path: str, params: dict[str, str] | None = None) -> str:
        if path == N.LIST_PATH:
            calls.append(dict(params or {}))
            return page
        return _detail("1. 개정 이유<br>가상 기준 합리화")

    monkeypatch.setattr(impfood_site, "get_html", get_html)
    r = N.collect(1, date(2026, 11, 23), date(2026, 11, 29), {"mode": "auto"})
    assert [i.title for i in r.items] == ["가상 기준 일부개정고시(제2026-1호)"]  # 탭1 글은 뺀다
    assert "가상 기준 합리화" in r.items[0].body
    assert calls[0]["tab2Page"] == "1" and calls[0]["active"] == N.TAB_ID


def test_notice_without_tab_is_structure_change(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(impfood_site, "get_html", lambda path, params=None: "<html></html>")
    r = N.collect(1, date(2026, 11, 23), date(2026, 11, 29), {"mode": "auto"})
    assert r.status == "failed" and "구조 변경" in r.message


def _gongo_item(seq: str, title: str, day: str) -> str:
    return (
        f'<li><div class="center_column"><a href="./view.do?seq={seq}&amp;page=1" class="title" '
        f'title="자세히보기"> {title} </a><div class="winfo"><p>담당부서 | 가상과</p></div>'
        '<ul class="bbs_file_list"><li><span>가상 첨부.hwp</span></li></ul></div>'
        f'<div class="right_column">{day}</div></li>'
    )


def test_notice_adds_mfds_gongo_by_category(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.b1_select.collect import mfds_board

    cats: list[str] = []

    def get_html(path: str, params: dict[str, str] | None = None) -> str:
        p = params or {}
        if path == N.LIST_PATH:
            return '<li id="tab2"></li>'  # 정보마루 탭은 비어 있음
        if path == mfds_board.LIST_URL:
            cats.append(p["data_stts_gubun"])
            return _gongo_item("7", "가상 원료 지정 공고(제2026-1호)", "2026-11-24") + _gongo_item(
                "6", "옛 공고", "2026-10-01"
            )
        return (
            '<div class="bbs_view01">가상 원료 지정 공고<br>공고 본문<br>다운받기<br>미리보기</div>'
            '<div class="bbs_satisfaction">만족도</div>'
        )

    monkeypatch.setattr(impfood_site, "get_html", get_html)
    cfg = {"mode": "auto", "mfds_categories": ["C1002", "C1008"]}
    r = N.collect(1, date(2026, 11, 23), date(2026, 11, 29), cfg)
    assert cats == ["C1002", "C1008"]
    assert [i.id for i in r.items] == ["mfds_notice:mfds-7"]  # 두 분야에 같은 글이면 한 번만
    body = r.items[0].body
    assert "공고 본문" in body and "다운받기" not in body and "만족도" not in body
    assert r.items[0].url == "https://www.mfds.go.kr/brd/m_76/view.do?seq=7"
    assert "식약처 공고(식품·위생용품) 1건" in r.message
