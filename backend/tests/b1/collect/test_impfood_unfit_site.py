"""B1-02 정보마루 수입식품 부적합 목록 (화면 읽기) + 기구 재질 단어(B1-10 words).

실제 사이트를 부르지 않는다. HTML은 2026-12-01 화면 구조를 본뜬 조각이고 회사·제품은 가상이다.
"""

from datetime import date
from urllib.parse import unquote

import pytest

from app.b1_select.collect import api_client, impfood_site
from app.b1_select.collect.base import CollectResult
from app.b1_select.collect.sources import impfood_unfit as U
from app.b1_select.food_type.normalize import find_food_types
from app.b1_select.match.customers import Customer, Keyword
from app.b1_select.match.rules import food_type_only


def _row(rid: str, ko: str, kind: str, item: str, country: str, maker: str, day: str) -> str:
    viol = "고무제 총휘발량 부적합 [결과: 1.8%, 기준규격: 0.5%이하]"
    return (
        f'<li><h4 style="min-height:80px !important;"><strong title="제품한글명">{ko}</strong>'
        '<span title="제품영문명">GASANG BOTTLE</span></h4><dl><dt><ul>'
        f'<li><strong>제품구분</strong><span title="제품구분">{kind}</span></li>'
        f'<li><strong>품목명</strong><span title="품목명">{item}</span></li>'
        f'<li><strong>제조국가</strong><span title="제조국가">{country}</span></li>'
        f'<li><strong>제조/수출회사</strong><span title="{maker}">{maker[:10]}</span></li>'
        f'</ul></dt><dd><ul><a href="#" id="{rid}">'
        "<li><strong>위반내역(시험항목/기준/결과)</strong>"
        f'<span title="{viol}">{viol[:12]}</span></li></a>'
        '<li><strong>처리기관</strong><span title="처리기관">경인청(가상)</span></li>'
        f'<li><strong>부적합일자</strong><span title="부적합일자">{day}</span></li>'
        "</ul></dd></dl></li>"
    )


PAGE = _row(
    "202600000002",
    "가상 일회용 젖병",
    "기구또는용기.포장",
    "폴리프로필렌",
    "중국",
    "GASANG PLASTIC PRODUCTS CO., LTD",
    "2026-11-25",
) + _row(
    "202600000001",
    "가상 옛 컵",
    "기구또는용기.포장",
    "유리제",
    "중국",
    "GASANG GLASS",
    "2026-11-10",
)


def test_parse_rows_uses_full_title_values() -> None:
    rows = U.parse_rows(PAGE)
    assert [r["key"] for r in rows] == ["site-202600000002", "site-202600000001"]
    f = rows[0]["fields"]
    assert f["식품유형/품목명"] == "폴리프로필렌"  # 기구는 품목명 = 재질
    assert f["제조/수출회사"] == "GASANG PLASTIC PRODUCTS CO., LTD"  # 잘린 글자 대신 title 전체
    assert f["위반내역"].endswith("기준규격: 0.5%이하]")
    assert f["제조국가"] == "중국" and rows[0]["posted_at"] == "2026-11-25"


def test_collect_merges_site_and_api(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, str]] = []

    def get_html(path: str, params: dict[str, str] | None = None) -> str:
        calls.append(dict(params or {}))
        return PAGE

    monkeypatch.setattr(impfood_site, "get_html", get_html)
    monkeypatch.setattr(
        api_client,
        "collect",
        lambda *a, **k: CollectResult(source=U.SOURCE_ID, status="ok", message="API 0건"),
    )
    cfg = {"mode": "api", "site": {"enabled": True, "class_codes": ["6"]}}
    r = U.collect(1, date(2026, 11, 23), date(2026, 11, 29), cfg)
    assert r.status == "ok" and [i.title for i in r.items] == ["가상 일회용 젖병"]
    assert "정보마루 부적합(기구) 1건" in r.message and "API 0건" in r.message
    assert calls[0]["srchClassCd"] == "6" and calls[0]["limit"] == U.PAGE_SIZE
    body = r.items[0].body
    assert "제조/수출회사: GASANG PLASTIC PRODUCTS CO., LTD" in body
    assert "식품유형/품목명: 폴리프로필렌" in body


def test_url_opens_page_where_row_was_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """12-08: 원문 링크는 그 글을 읽은 쪽 + 행 위치. 2쪽 글이 1쪽으로 열리지 않는다."""
    page1 = _row(
        "202600000003", "가상 새 컵", "기구또는용기.포장", "유리제", "중국", "GASANG", "2026-11-27"
    )
    page2 = _row(
        "202600000002", "가상 젖병", "기구또는용기.포장", "고무제", "중국", "GASANG", "2026-11-24"
    )
    old = _row(
        "202600000001", "가상 옛 컵", "기구또는용기.포장", "유리제", "중국", "GASANG", "2026-11-10"
    )
    pages = {"1": page1, "2": page2 + old}
    monkeypatch.setattr(impfood_site, "get_html", lambda path, params=None: pages[params["page"]])
    rows, _ = U.site_rows(date(2026, 11, 21), date(2026, 11, 27), ["6"])
    url = {r["title"]: r["url"] for r in rows}
    assert "getList?page=1&limit=50&srchClassCd=6#202600000003:~:text=" in url["가상 새 컵"]
    assert "getList?page=2&limit=50&srchClassCd=6#202600000002:~:text=" in url["가상 젖병"]


def test_url_finds_whole_card_text() -> None:
    """12-12 KHW: #행 번호만 쓰면 위반내역 줄이 화면 맨 위로 가서 제목이 잘린다.
    브라우저 글자 찾기로 화면에 보이는 제품명 ~ 위반내역을 찾아 카드 전체가 보이게 한다.
    못 찾으면 앞의 #행 번호로 간다(예전과 같음)."""
    page = _row("202600000009", "가상 컵-세트, 2종", "기구", "유리제", "중국", "G", "2026-11-27")
    rows = U.parse_rows(page)
    url = U.page_url(1, "6", rows[0]["key"], rows[0]["find"])
    anchor = url.split("#", 1)[1]
    assert anchor.startswith("202600000009:~:text=")
    words = anchor.split(":~:text=", 1)[1]
    start, end = words.split(",")  # 제품명,위반내역 (쉼표는 칸 나눔 하나뿐)
    # '-'·','는 글자 찾기 문법 기호라 바꿔 적는다
    assert unquote(start) == "가상 컵-세트, 2종" and "-" not in start and "," not in start
    assert unquote(end) == "고무제 총휘발량 부적합"  # 화면에 보이는(잘린) 글자 그대로
    # 찾을 글자가 없으면 예전처럼 행 번호만
    assert U.page_url(1, "6", "site-202600000009").endswith("#202600000009")


def test_truncated_violation_drops_half_word() -> None:
    """#181 리뷰: 화면 위반내역이 '…'로 잘려 끝 낱말이 반쪽이면 그 낱말을 빼고 찾는다."""
    assert U._whole_words("고무제 총휘발량 부적…") == "고무제 총휘발량"
    assert U._whole_words("총휘발량 부적합[기준:0.5% 이하...") == "총휘발량 부적합[기준:0.5%"
    # 안 잘린 글은 그대로
    assert U._whole_words("고무제 총휘발량 부적합") == "고무제 총휘발량 부적합"
    assert U._whole_words("총휘발량…") == "총휘발량"  # 낱말이 하나뿐이면 그대로


def test_material_words_found_in_notice_text() -> None:
    text = "「기구 및 용기·포장의 기준 및 규격」 일부개정: 불소수지 및 폴리프로필렌 용출 규격 개정"
    assert {"불소수지", "폴리프로필렌"} <= set(find_food_types(text))
    container = Customer(
        customer_id="H000001",
        display_name="가상 용기 고객사",
        keywords=[Keyword(food_type="불소수지")],
    )
    m = food_type_only.apply_text("law:1", text, container)
    assert m is not None and "불소수지" in m.reason


def test_recall_items_marked_domestic_recall(monkeypatch: pytest.MonkeyPatch) -> None:
    """12-11: 회수·판매중지(API) 항목만 제목·제품명 앞에 [국내 회수]. 정보마루 부적합은 그대로."""
    from app.b1_select.collect.base import rows_to_result
    from app.b1_select.extract import service as extract
    from app.b1_select.extract import table_mapper

    row = {
        "key": "R1",
        "title": "가상 과자",
        "posted_at": "2026-11-25",
        "url": None,
        "body": "",
        "fields": {"제품명": "가상 과자", "식품유형": "과자", "부적합 사유": "이물(금속) 혼입"},
    }
    start, end = date(2026, 11, 23), date(2026, 11, 29)
    api = rows_to_result(U.SOURCE_ID, [row], 1, start, end, label="API")
    monkeypatch.setattr(impfood_site, "get_html", lambda path, params=None: PAGE)
    monkeypatch.setattr(api_client, "collect", lambda *a, **k: api)
    cfg = {"mode": "api", "site": {"enabled": True, "class_codes": ["6"]}}

    r = U.collect(1, start, end, cfg)

    by_title = {i.title: i for i in r.items}
    assert set(by_title) == {"가상 일회용 젖병", "[국내 회수] 가상 과자"}
    recall = by_title["[국내 회수] 가상 과자"]
    assert recall.id == api.items[0].id  # id는 그대로
    assert "제품명: [국내 회수] 가상 과자" in recall.body
    pairs = {k.strip(): v for k, v in extract.LINE.findall(recall.body)}
    fields = table_mapper.map_row(pairs)  # 추출 단계가 본문 줄을 칸으로 옮기는 방식
    assert fields["product_name_ko"] == "[국내 회수] 가상 과자"  # 카드·메일은 제품명을 먼저 씀
    assert fields["food_type_raw"] == "과자"
    assert (
        U.mark_recall(U.mark_recall(api)).items[0].title == "[국내 회수] 가상 과자"
    )  # 두 번 안 붙음
    assert U.RECALL_MARK == table_mapper.KEEP_MARK  # 수집·추출이 같은 표시를 쓴다


def test_recall_api_off_skips_api_without_manual_note(monkeypatch: pytest.MonkeyPatch) -> None:
    """12-11 KHW: api.enabled=false면 회수 API를 부르지 않고 '수동 업로드' 안내도 없다."""

    def no_api(*a: object, **k: object) -> CollectResult:
        raise AssertionError("꺼진 회수 API를 불렀다")

    monkeypatch.setattr(impfood_site, "get_html", lambda path, params=None: PAGE)
    monkeypatch.setattr(api_client, "collect", no_api)
    cfg = {
        "mode": "api",
        "site": {"enabled": True, "class_codes": ["6"]},
        "api": {"enabled": False},
    }
    r = U.collect(1, date(2026, 11, 23), date(2026, 11, 29), cfg)
    assert r.status == "ok" and [i.title for i in r.items] == ["가상 일회용 젖병"]
    assert "수동 업로드" not in r.message and "API" not in r.message
    assert not api_client.uses_api(U.SOURCE_ID, cfg)  # Supabase(공식 API 자료만)에도 안 올림


def test_recall_api_off_in_config() -> None:
    """시연 속도 때문에 기본은 꺼 둔다 (12-11 KHW)."""
    from app.b1_select.collect import service

    cfg = next(s for s in service.source_config() if s["id"] == U.SOURCE_ID)
    assert api_client.api_enabled(cfg) is False
