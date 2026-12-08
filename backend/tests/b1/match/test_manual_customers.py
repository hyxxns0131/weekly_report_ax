"""B1-11·B1-15 화면 입력 화주 + 품목 (2026-12 기업 피드백). 화주는 모두 가상(A사·B사)."""

import json

import pytest
from fastapi.testclient import TestClient

from app.b1_select.match import customer_drive, manual_customers, service
from app.b1_select.match.customers import Customer, load_customers
from app.b1_select.match.manual_customers import ManualInput, parse_products
from app.core.schema import Confidence, ExtractedInfo, MatchRule


def _customer(products: str) -> Customer:
    return Customer(
        customer_id="M001",
        display_name="A사",
        keywords=parse_products(products),
        manual=True,
        products=products,
    )


def test_parse_products_formats() -> None:
    ks = parse_products("주류(과실주, 위스키)\n냉동새우; 과자류(과자, 캔디류)")
    assert [(k.food_type, k.group) for k in ks] == [
        ("과실주", "주류"),
        ("위스키", "주류"),
        ("냉동새우", None),
        ("과자", "과자류"),
        ("캔디류", "과자류"),
    ]
    assert [k.food_type for k in parse_products("주류()")] == ["주류"]
    assert [k.food_type for k in parse_products("주류(위스키), 냉동새우")] == ["위스키", "냉동새우"]
    assert parse_products("  ") == []


def test_sub_type_matches_high_without_origin() -> None:
    c = _customer("주류(과실주, 위스키)")
    [m] = service.judge(ExtractedInfo(item_id="x", food_type_raw="위스키"), [c])
    assert m.rule == MatchRule.origin_food_type and m.confidence == Confidence.high


def test_group_only_is_review_needed() -> None:
    c = _customer("주류(과실주, 위스키)")
    info = ExtractedInfo(item_id="x", food_type_raw="맥주", origin_country="독일")
    [m] = service.judge(info, [c])
    assert m.rule == MatchRule.food_type_parent and m.confidence == Confidence.medium
    assert "상위 품목 '주류'만 일치" in m.reason and "검토 필요" in m.reason


def test_item_under_single_product_is_high() -> None:
    [m] = service.judge(ExtractedInfo(item_id="x", food_type_raw="위스키"), [_customer("주류")])
    assert m.confidence == Confidence.high and "품목 '주류'에 속함" in m.reason


def test_unknown_word_exact_only_with_note() -> None:
    c = _customer("가상특수품목")
    [m] = service.judge(ExtractedInfo(item_id="x", food_type_raw="가상특수품목"), [c])
    assert "식품유형 표에 없는 품목" in m.reason
    assert service.judge(ExtractedInfo(item_id="y", food_type_raw="가상특수"), [c]) == []


def test_unrelated_not_matched() -> None:
    c = _customer("주류(과실주, 위스키)")
    assert service.judge(ExtractedInfo(item_id="x", food_type_raw="냉동새우"), [c]) == []


def test_disable_maker_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    c = Customer(customer_id="C9", display_name="B사", makers=["Virtual Co."])
    info = ExtractedInfo(item_id="x", maker="VIRTUAL CO., LTD")
    assert service.judge(info, [c])[0].rule == MatchRule.maker
    monkeypatch.setattr(service, "disabled_rules", lambda: {"maker"})
    assert service.judge(info, [c]) == []


def test_store_add_update_delete() -> None:
    a = manual_customers.add(ManualInput(display_name=" A사 ", products="주류(위스키)"))
    b = manual_customers.add(ManualInput(display_name="B사", products="냉동새우"))
    assert (a.customer_id, b.customer_id) == ("M001", "M002")
    assert a.display_name == "A사" and a.manual
    assert {c.customer_id for c in load_customers()} >= {"M001", "M002"}  # 샘플 + 입력
    manual_customers.update("M001", ManualInput(display_name="A사", products="과자류(과자)"))
    assert [k.food_type for k in manual_customers.load()[0].keywords] == ["과자"]
    manual_customers.delete("M002")
    assert [c.customer_id for c in manual_customers.load()] == ["M001"]
    with pytest.raises(manual_customers.ManualError):
        manual_customers.add(ManualInput(display_name="", products="주류"))


def test_deleted_id_is_never_reused() -> None:
    """지운 화주 번호를 새 화주에게 다시 주지 않는다 (12-08): 지난 기록이 ID로만 남아 있어서."""
    manual_customers.add(ManualInput(display_name="A사", products="주류"))
    manual_customers.add(ManualInput(display_name="B사", products="냉동새우"))
    manual_customers.delete("M002")  # 가장 큰 번호를 지워도
    c = manual_customers.add(ManualInput(display_name="C사", products="과자"))
    assert c.customer_id == "M003"
    manual_customers.delete("M003")
    manual_customers.delete("M001")  # 다 지워도
    assert manual_customers.add(ManualInput(display_name="D사", products="과자")).customer_id == (
        "M004"
    )


def test_old_file_without_last_id() -> None:
    """번호 기록이 없던 예전 파일도: 지우는 순간 그 번호를 기록한다."""
    p = manual_customers.store_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    row = {"customer_id": "M005", "display_name": "A사", "products": "주류"}
    p.write_text(json.dumps({"customers": [row]}), encoding="utf-8")
    manual_customers.delete("M005")
    assert manual_customers.add(ManualInput(display_name="B사", products="과자")).customer_id == (
        "M006"
    )


def test_drive_last_id_kept_on_pull(monkeypatch: pytest.MonkeyPatch) -> None:
    """다른 PC가 드라이브에 남긴 마지막 번호도 따른다."""
    monkeypatch.setattr(manual_customers, "folder_id", lambda: "virtual-folder")
    pushed: list[int] = []
    monkeypatch.setattr(
        customer_drive,
        "pull",
        lambda fid: ([], customer_drive.DriveResult(ok=True, last_id=7)),
    )
    monkeypatch.setattr(
        customer_drive,
        "push",
        lambda fid, rows, last_id=0: pushed.append(last_id) or customer_drive.DriveResult(ok=True),
    )
    manual_customers.refresh(force=True)
    c = manual_customers.add(ManualInput(display_name="A사", products="주류"))
    assert c.customer_id == "M008" and pushed[-1] == 8


def test_manual_customer_api(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    base = "/api/b1/settings/customers/manual"
    res = client.post(base, json={"display_name": "A사", "products": "주류(위스키)"}, headers=h)
    assert res.status_code == 200, res.text
    cid = res.json()["customer_id"]
    assert res.json()["keywords"] == [
        {"origin_country": None, "food_type": "위스키", "group": "주류"}
    ]
    bad = client.post(base, json={"display_name": "B사", "products": ""}, headers=h)
    assert bad.status_code == 422 and "품목" in bad.json()["detail"]
    all_rows = client.get("/api/b1/settings/customers", headers=h).json()
    assert any(r["customer_id"] == cid and r["manual"] for r in all_rows)
    put = client.put(f"{base}/{cid}", json={"display_name": "A사", "products": "맥주"}, headers=h)
    assert put.status_code == 200
    assert client.delete(f"{base}/{cid}", headers=h).status_code == 204
    assert client.delete(f"{base}/{cid}", headers=h).status_code == 404


def test_products_added_to_contracted_customer(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """계약 고객사(샘플 C002 B사)를 고르면 품목이 그 고객사에 붙고, 카드가 따로 생기지 않는다."""
    body = {"display_name": "B사", "products": "주류(과실주)", "base_id": "C002"}
    res = client.post("/api/b1/settings/customers/manual", json=body, headers=auth_headers)
    assert res.status_code == 200, res.text
    assert res.json()["base_id"] == "C002"
    rows = {c.customer_id: c for c in load_customers()}
    assert res.json()["customer_id"] not in rows  # 따로 생기지 않음
    b = rows["C002"]
    assert "과실주" in [k.food_type for k in b.keywords] and "주류(과실주)" in b.products
    listed = client.get("/api/b1/settings/customers/manual", headers=auth_headers).json()
    assert [r["base_id"] for r in listed] == ["C002"]  # 입력 목록에는 보인다
    # 입력 품목은 3-1 규칙(상위 품목)도 쓴다: 맥주 ↔ 주류(과실주) → 검토 필요
    [m] = service.judge(ExtractedInfo(item_id="x", food_type_raw="맥주"), [b])
    assert m.customer_id == "C002" and m.confidence == Confidence.medium


def test_unknown_base_stays_separate() -> None:
    """계약 고객사를 못 읽으면(드라이브 끊김 등) 입력한 화주를 따로 둔다."""
    manual_customers.add(ManualInput(display_name="D사", products="냉동새우", base_id="HXXXXXX"))
    assert any(c.display_name == "D사" and c.manual for c in load_customers())
