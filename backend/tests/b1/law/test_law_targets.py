"""B1-13 법령 대상 제품·조건 (12-09): AI 초안 근거 검사, 담당자 수정본, 법령 판정.

고객사는 가상 샘플(A사 C001 = 위스키 등)이다.
"""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b1_select.law import ai_summary, targets
from app.core import llm

SOURCE = (
    "가상 주류 표시 고시 일부개정\n"
    "제3조 위스키, 브랜디는 원산지를 주표시면에 표시하여야 한다.\n"
    "수입자는 2027년 1월 1일부터 개정 표시를 적용한다."
)


def _ai(target: dict[str, str], conditions: str = "- 주표시면에 원산지 표시") -> Any:
    def fake(*_: Any, **__: Any) -> dict[str, Any]:
        return {"summary": "- 원산지 표시 위치 변경", "target": target, "conditions": conditions}

    return fake


def test_named_target_kept_when_evidence_in_source(monkeypatch: pytest.MonkeyPatch) -> None:
    ev = "위스키, 브랜디는 원산지를 주표시면에 표시하여야 한다."
    monkeypatch.setattr(
        llm, "call_json", _ai({"scope": "named", "products": "위스키, 브랜디", "evidence": ev})
    )
    s = ai_summary.summarize_text(SOURCE, {})
    assert (s.target_scope, s.target_products) == ("named", "위스키, 브랜디")
    assert s.conditions == "- 주표시면에 원산지 표시"
    assert s.prompt_version == "law_summary.v2"


def test_target_without_real_evidence_becomes_unclear(monkeypatch: pytest.MonkeyPatch) -> None:
    """AI가 원문에 없는 근거로 품목을 채우면 '확인 필요'로 내린다 (AGENTS 0-6)."""
    fake = {"scope": "named", "products": "과실주", "evidence": "과실주는 표시한다."}
    monkeypatch.setattr(llm, "call_json", _ai(fake))
    s = ai_summary.summarize_text(SOURCE, {})
    assert (s.target_scope, s.target_products, s.target_evidence) == ("unclear", "", "")


def test_all_scope_and_excerpt(monkeypatch: pytest.MonkeyPatch) -> None:
    def off(*_: Any, **__: Any) -> dict[str, Any]:
        raise llm.AiError("AI 꺼짐")

    monkeypatch.setattr(llm, "call_json", off)
    t = ai_summary.checked_target(
        ai_summary._Target(scope="all", products="아무거나", evidence="수입자는 2027년"), SOURCE
    )
    assert (t.scope, t.products) == ("all", targets.ALL_FOODS)
    off = ai_summary.summarize_text(SOURCE, {})  # AI 실패 → 발췌, 대상 제품 확인 필요
    assert off.by == "excerpt" and off.target_scope == "unclear"


def test_unclear_target_makes_law_review_only_with_customers(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    from app.b1_select.law import customers as law_customers
    from app.b1_select.match.customers import load_customers
    from app.core.schema import Label, LawChange
    from app.core.storage import repo

    h = auth_headers
    run = client.post("/api/core/runs", json={"reference_date": "2026-12-04"}, headers=h).json()
    law = LawChange(id="law:t1", law_name="가상 표시 고시", effective_at=date(2026, 12, 2))
    repo.save_law(run["id"], law)
    base = f"/api/b1/runs/{run['id']}/law"
    # AI 초안: 대상 제품 확인 필요
    store = {"law:t1": ai_summary.Summary(text="- 요지", by="ai", prompt_version="law_summary.v2")}
    ai_summary._save(store)
    cs = load_customers()

    # 관련 고객사 없음 → 대상 제품이 애매해도 그냥 "관련 고객사 없음"
    assert law_customers.state(run["id"], law, cs) == Label.irrelevant
    t = client.get(f"{base}/targets", headers=h).json()["law:t1"]
    assert t["unclear"] is True and t["source"] == "ai"

    # 고객사 확정 + 대상 제품 애매 → 검토 필요 (메일로 안 감)
    on = {"customer_ids": ["C001"], "matched": True}
    client.put(f"{base}/law:t1/customers", json=on, headers=h)
    assert law_customers.state(run["id"], law, cs) == Label.review_needed
    assert client.get(f"{base}/customers", headers=h).json() == {}

    # 담당자가 대상 제품을 적으면 관련 → 메일로 감. 법령 id 기준으로 저장
    res = client.put(
        "/api/b1/law/law:t1/target",
        json={"products": "위스키", "conditions": "- 표시 확인"},
        headers=h,
    )
    assert res.status_code == 200
    body = res.json()
    assert (body["source"], body["unclear"], body["edited_by"]) == ("staff", False, "test_admin")
    assert client.get(f"{base}/customers", headers=h).json()["law:t1"] == ["C001"]

    # 둘 다 비우면 AI 초안으로 돌아간다
    back = client.put("/api/b1/law/law:t1/target", json={}, headers=h).json()
    assert back["source"] == "ai" and back["unclear"] is True
    assert client.put("/api/b1/law/law:x/target", json={}, headers=h).status_code == 404


def test_staff_products_feed_customer_match() -> None:
    """담당자가 적은 대상 제품도 고객사 키워드 판단에 쓴다 (A사 = 위스키)."""
    from app.b1_select.law import customers as law_customers
    from app.b1_select.match.customers import load_customers
    from app.core.schema import LawChange

    law = LawChange(id="law:t2", law_name="가상 고시")
    assert not law_customers.judge_law(law, load_customers())
    targets.save("law:t2", "위스키", "", "test_admin")
    assert any(m.customer_id == "C001" for m in law_customers.judge_law(law, load_customers()))


def test_evidence_with_wrong_list_number_still_counts() -> None:
    """12-09 실제 사례: 원문 '1) 「식품의 기준 및 규격」에 …'을 AI가 '2) …'로 옮겼다."""
    src = "가. 시행일 조정 1) 「가상 규격」에 당류 및 식용유지류의 표시 시행일을 바꿈."
    t = ai_summary.checked_target(
        ai_summary._Target(
            scope="named",
            products="당류, 식용유지류, 과실주",  # 과실주는 원문에 없다 → 뺀다
            evidence="2) 가상 규격에 당류 및 식용유지류의 표시 시행일을 바꿈.",
        ),
        src,
    )
    assert (t.scope, t.products) == ("named", "당류, 식용유지류")


def test_customer_item_keyword_matches_text_even_if_not_in_dictionary() -> None:
    """식품유형 사전에 없는 담당자 품목 키워드(당류)도 본문에 있으면 후보."""
    from app.b1_select.match.customers import Customer, Keyword
    from app.b1_select.match.rules import food_type_only

    c = Customer(customer_id="H0001", display_name="A사", keywords=[Keyword(food_type="당류")])
    m = food_type_only.apply_text("law:1", "당류 및 식용유지류의 표시 기준", c)
    assert m is not None and "당류" in m.reason
    one = Customer(customer_id="H0002", display_name="B사", keywords=[Keyword(food_type="차")])
    assert food_type_only.apply_text("law:1", "차량 표시 기준", one) is None


def test_keyword_under_parent_named_in_text() -> None:
    """12-09 실제 사례: 고객사 키워드 '물엿' + 법령 본문 '당류'(물엿의 상위 유형) → 후보."""
    from app.b1_select.match.customers import Customer, Keyword
    from app.b1_select.match.rules import food_type_only

    c = Customer(customer_id="H0003", display_name="A사", keywords=[Keyword(food_type="물엿")])
    m = food_type_only.apply_text("law:1", "당류 및 식용유지류의 표시 시행일 조정", c)
    assert m is not None and "당류" in m.reason and "물엿" in m.reason
    assert m.confidence == "medium"


def test_customer_products_under_law_target() -> None:
    """카드 '대상 제품: A사 물엿 (당류, 식용유지류)'에 쓰는 고객사 품목 (12-09)."""
    from app.b1_select.law import customers as law_customers
    from app.b1_select.match.customers import Customer, Keyword
    from app.core.schema import LawChange

    targets.save("law:t3", "당류, 식용유지류", "", "test_admin")
    law = LawChange(id="law:t3", law_name="가상 표시기준")
    c = Customer(
        customer_id="H0004",
        display_name="A사",
        keywords=[Keyword(food_type="물엿"), Keyword(food_type="위스키")],
    )
    assert law_customers.products_of(law, c) == ["물엿"]
