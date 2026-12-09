"""B1-15 전체 키워드 탭 표 ↔ 등록/수정 탭 쌍방향, 원본 추가·제외, 원본 새 키워드 알림 (12-09).

고객사는 가상 샘플(A사 C001: 영국 위스키, 프랑스 과실주, 일반증류주, 중국 냉동새우)·가상 신규사.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b1_select.match import customers as customers_mod
from app.b1_select.match.customers import Customer, Keyword, load_customers
from app.b1_select.match.manual_customers import ManualInput, keywords_of, table_text

KW = "/api/b1/settings/customers/{}/keywords"
MANUAL = "/api/b1/settings/customers/manual"
ORIG = [("위스키", "영국"), ("과실주", "프랑스"), ("일반증류주", None), ("냉동새우", "중국")]


def _c(cid: str) -> Customer:
    return next(c for c in load_customers() if c.customer_id == cid)


def _pairs(ks: list[Keyword]) -> list[tuple[str, str | None]]:
    return [(k.food_type, k.origin_country) for k in ks]


def _row(food: str, origin: str | None) -> dict[str, Any]:
    return {"food_type": food, "origin_country": origin or ""}


def _manual(client: TestClient, h: dict[str, str]) -> list[dict[str, Any]]:
    res: list[dict[str, Any]] = client.get(MANUAL, headers=h).json()
    return res


def test_table_text_round_trip() -> None:
    table = [
        Keyword(food_type="과실주", group="주류", origin_country="프랑스"),
        Keyword(food_type="위스키", group="주류", origin_country="프랑스"),
        Keyword(food_type="물엿", origin_country=None),
        Keyword(food_type="위스키", origin_country="영국"),
    ]
    text, origins = table_text(table)
    assert origins == []
    assert text == "프랑스: 주류(과실주, 위스키)\n물엿\n영국: 위스키"
    back = keywords_of(ManualInput(display_name="x", products=text))
    assert set(_pairs(back)) == set(_pairs(table))
    same = [
        Keyword(food_type="물엿", origin_country="태국"),
        Keyword(food_type="설탕", origin_country="태국"),
    ]
    assert table_text(same) == ("물엿\n설탕", ["태국"])  # 같은 원산지는 원산지 칸에 한 번


def test_only_country_prefix_is_origin() -> None:
    """줄 앞 "나라: "만 원산지로 본다. "제품명: 가상 잼"처럼 나라가 아니면 글 그대로 키워드."""
    got = keywords_of(ManualInput(display_name="x", products="일본: 녹차\n제품명: 가상 잼"))
    assert ("녹차", "일본") in _pairs(got)
    assert all(k.origin_country is None for k in got if k.food_type != "녹차")


def test_contracted_table_saves_added_and_excluded(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    h = auth_headers
    assert _pairs(_c("C001").keywords) == ORIG and not _c("C001").keywords_edited
    # 과실주 지움, 위스키 원산지 영국 → 미국, 물엿 추가
    table = [
        _row("위스키", "미국"),
        _row("일반증류주", None),
        _row("냉동새우", "중국"),
        _row("물엿", None),
    ]
    res = client.put(KW.format("C001"), json={"keywords": table}, headers=h)
    assert res.status_code == 200
    c = _c("C001")
    assert c.keywords_edited
    assert _pairs(c.keywords) == [
        ("일반증류주", None),
        ("냉동새우", "중국"),
        ("위스키", "미국"),
        ("물엿", None),
    ]
    assert _pairs(c.excluded) == [("위스키", "영국"), ("과실주", "프랑스")]
    assert _pairs(c.added) == [("위스키", "미국"), ("물엿", None)]

    # 표 → 등록/수정 탭: 덧붙인 등록 하나에 추가(키워드 글)와 제외가 보인다
    [reg] = _manual(client, h)
    assert reg["base_id"] == "C001"
    assert reg["products"] == "미국: 위스키\n물엿"
    excluded = [Keyword(**k) for k in reg["excluded"]]
    assert _pairs(excluded) == [("위스키", "영국"), ("과실주", "프랑스")]

    # 등록/수정 탭 → 표: 제외를 풀고 추가를 바꾸면 표도 바뀐다
    body = {
        "display_name": reg["display_name"],
        "base_id": "C001",
        "products": "설탕",
        "excluded": "영국: 위스키",
    }
    assert client.put(f"{MANUAL}/{reg['customer_id']}", json=body, headers=h).status_code == 200
    assert _pairs(_c("C001").keywords) == [
        ("과실주", "프랑스"),
        ("일반증류주", None),
        ("냉동새우", "중국"),
        ("설탕", None),
    ]

    # [원본으로 되돌리기]
    assert client.delete(KW.format("C001"), headers=h).status_code == 200
    assert _pairs(_c("C001").keywords) == ORIG and not _c("C001").keywords_edited
    assert _manual(client, h) == []


def test_new_original_keyword_is_used_and_announced(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    h = auth_headers
    table = [_row(f, o) for f, o in ORIG if f != "과실주"]  # 과실주만 제외
    client.put(KW.format("C001"), json={"keywords": table}, headers=h)
    assert _c("C001").new_base == []

    # 드라이브 원본에 와인이 새로 생김 → 바로 판단에 쓰고(A) 알린다
    real = customers_mod._base

    def with_wine() -> list[Customer]:
        out = [c.model_copy(deep=True) for c in real()]
        out[0].keywords.append(Keyword(food_type="와인", origin_country="칠레"))
        return out

    monkeypatch.setattr(customers_mod, "_base", with_wine)
    c = _c("C001")
    assert ("와인", "칠레") in _pairs(c.keywords)
    assert ("과실주", "프랑스") not in _pairs(c.keywords)  # 제외는 그대로
    assert _pairs(c.new_base) == [("와인", "칠레")]

    # [제외하기]: 와인을 빼고 알림을 지운다
    ack = f"{KW.format('C001')}/ack"
    res = client.post(ack, json={"keywords": [_row("와인", "칠레")]}, headers=h)
    assert res.status_code == 200
    c = _c("C001")
    assert c.new_base == [] and ("와인", "칠레") not in _pairs(c.keywords)
    assert ("과실주", "프랑스") in _pairs(c.excluded)  # 앞서 뺀 것도 남아 있다


def test_ack_without_registration_only_records(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """[확인]만 누르면 키워드는 그대로, 원본 확인 기록만 남는다."""
    h = auth_headers
    ack = f"{KW.format('C001')}/ack"
    assert client.post(ack, json={"keywords": []}, headers=h).status_code == 200
    c = _c("C001")
    assert _pairs(c.keywords) == ORIG and c.new_base == [] and not c.keywords_edited


def test_new_customer_both_ways(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    made = client.post(
        MANUAL, json={"display_name": "가상 신규사", "products": "물엿\n설탕"}, headers=h
    )
    cid = made.json()["customer_id"]
    # 표에서 설탕을 지우고 물엿에 원산지 → 등록 글도 바뀐다
    client.put(KW.format(cid), json={"keywords": [_row("물엿", "태국")]}, headers=h)
    [reg] = _manual(client, h)
    assert (reg["products"], reg["origins"]) == ("물엿", ["태국"])
    assert _pairs(_c(cid).keywords) == [("물엿", "태국")]

    # 등록/수정 탭에서 원산지 칸을 비우고 품목을 더하면 표도 바뀐다
    body = {"display_name": "가상 신규사", "products": "물엿\n설탕"}
    client.put(f"{MANUAL}/{cid}", json=body, headers=h)
    assert _pairs(_c(cid).keywords) == [("물엿", None), ("설탕", None)]


def test_bad_table_is_refused(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    res = client.put(KW.format("C001"), json={"keywords": [_row("물엿", "중궁")]}, headers=h)
    assert res.status_code == 422 and "중궁" in res.json()["detail"]
    assert client.put(KW.format("C001"), json={"keywords": []}, headers=h).status_code == 422
    assert client.put(KW.format("NOPE"), json={"keywords": []}, headers=h).status_code == 404
    assert _manual(client, h) == []  # 아무것도 저장하지 않음


def test_registration_refuses_unknown_origin(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """등록/수정 탭 원산지 칸의 오타도 저장하지 않는다 (12-09)."""
    body = {"display_name": "가상 신규사", "products": "물엿", "origins": ["태국", "중궁"]}
    res = client.post(MANUAL, json=body, headers=auth_headers)
    assert (
        res.status_code == 422
        and "중궁" in res.json()["detail"]
        and "태국" not in res.json()["detail"]
    )
    assert _manual(client, auth_headers) == []
