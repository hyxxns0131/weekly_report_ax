"""B1-06 경인청 수입검사 뉴스레터 (경인청 공지사항 게시판 읽기 + hwpx 첨부).

실제 사이트를 부르지 않는다. HTML은 2026-12-02 화면 구조를 본뜬 조각이고 글·회사는 가상이다.
"""

import io
import zipfile
from datetime import date
from typing import Any

import httpx
import pytest

from app.b1_select.collect import hwpx, impfood_site, web
from app.b1_select.collect.sources import gyeongin_newsletter as N

WEEK = (1, date(2026, 11, 9), date(2026, 11, 15))


def _item(seq: str, title: str, day: str) -> str:
    return (
        f'<li><div class="center_column"><a href="./view.do?seq={seq}&amp;page=1" class="title"'
        f' title="자세히보기">\n {title}\n</a><div class="winfo"><p>기관명 | 경인지방청</p>'
        f'</div></div><div class="right_column">{day}</div></li>'
    )


LIST = (
    _item("900", "의료기기 뉴스레터(제19호)", "2026-11-12")
    + _item("901", "경인식약청 11월 수입검사 뉴스레터(92호)", "2026-11-11")
    + _item("899", "가상 설명회 개최 알림", "2026-11-01")
)
DETAIL = (
    '<div class="bbs_view01"><p>가상 뉴스레터를 올립니다.</p>'
    '<ul class="bbs_file_view_list"><li><div class="bbs_file_cont">'
    "<strong>(202611)가상 수입검사 뉴스레터.hwpx</strong>"
    '<a href="./down.do?brd_id=rgn0003&amp;seq=901&amp;file_seq=1" class="bbs_icon_filedown">'
    '다운받기</a></div></li><li><div class="bbs_file_cont"><strong>붙임 목록.pdf</strong>'
    '<a href="./down.do?brd_id=rgn0003&amp;seq=901&amp;file_seq=2">다운받기</a></div></li></ul>'
    '</div><div class="bbs_satisfaction"></div>'
)


def _hwpx(*paras: str) -> bytes:
    xml = "".join(f"<hp:p><hp:run><hp:t>{p}</hp:t></hp:run></hp:p>" for p in paras)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/hwp+zip")
        z.writestr("Contents/section0.xml", f"<hs:sec>{xml}</hs:sec>")
    return buf.getvalue()


def _site(monkeypatch: pytest.MonkeyPatch, list_html: str = LIST) -> list[str]:
    downloads: list[str] = []

    def get_html(path: str, params: dict[str, str] | None = None) -> str:
        return list_html if path == N.LIST_URL else DETAIL

    def get(url: str, params: Any = None) -> httpx.Response:
        downloads.append(url)
        return httpx.Response(200, content=_hwpx("◆ 수입식품등 검사지시", "○ 가상국 과자 / 소브산"))

    monkeypatch.setattr(impfood_site, "get_html", get_html)
    monkeypatch.setattr(web, "get", get)
    return downloads


def test_reads_only_import_newsletter_with_hwpx(monkeypatch: pytest.MonkeyPatch) -> None:
    downloads = _site(monkeypatch)
    r = N.collect(*WEEK, {"mode": "auto"})
    assert r.status == "ok" and r.message.startswith("게시판 금주 1건")
    (item,) = r.items
    assert item.title == "경인식약청 11월 수입검사 뉴스레터(92호)"
    assert item.id == "gyeongin_newsletter:gyeongin-901"
    assert item.url == "https://www.mfds.go.kr/brd/m_841/view.do?seq=901"
    assert "○ 가상국 과자 / 소브산" in item.body  # hwpx 첨부 글자
    assert "첨부 못 읽음(원문 확인 필요): 붙임 목록.pdf" in item.body
    assert downloads == [
        "https://www.mfds.go.kr/brd/m_841/down.do?brd_id=rgn0003&seq=901&file_seq=1"
    ]


def test_week_without_newsletter(monkeypatch: pytest.MonkeyPatch) -> None:
    _site(monkeypatch)
    r = N.collect(1, date(2026, 11, 16), date(2026, 11, 22), {"mode": "auto"})
    assert r.status == "ok" and r.items == []
    assert r.message == "게시판 금주 0건 (뉴스레터는 월 1회 발간)"


def test_structure_change_is_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    _site(monkeypatch, list_html="<html>바뀐 화면</html>")
    r = N.collect(*WEEK, {"mode": "auto"})
    assert r.status == "failed" and "화면 구조 변경 의심" in r.message


def test_hwpx_text_and_bad_file() -> None:
    assert hwpx.text(_hwpx("첫 줄", "&lt;둘째&gt; 줄")) == "첫 줄\n<둘째> 줄"
    with pytest.raises(hwpx.HwpxError):
        hwpx.text(b"%PDF-1.7 not a zip")
