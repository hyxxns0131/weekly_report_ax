"""12-10 마감한 주는 그대로 둔다 (b1_select/closed.py).
고객사는 가상 샘플(A사 C001, B사 C002). 모든 자료는 가상이다."""

import pytest
from fastapi.testclient import TestClient

from app.b1_select.law import customers as law_customers
from app.b1_select.match import customers as customers_mod
from app.core.schema import Confidence, CustomerMatch, LawChange, MatchRule
from app.core.storage import local_db, repo
from tests.b1.match.test_safety_1209 import _item, _run


def _close(run_id: int) -> None:
    local_db.close_run(run_id, "tester")


def test_closed_week_blocks_changes(client: TestClient, auth_headers: dict[str, str]) -> None:
    """마감한 주는 수집·업로드·분석·관련/무관·고객사·추출 칸을 바꾸지 않는다 (409)."""
    h = auth_headers
    run_id = _run(client, h)
    whisky = _item(client, h, run_id, "위스키")
    _close(run_id)

    for res in (
        client.post(f"/api/b1/runs/{run_id}/collect", json={"sources": ["mfds_notice"]}, headers=h),
        client.post(
            f"/api/b1/runs/{run_id}/upload",
            json={"source": "manual", "kind": "text", "content": "가상 공문"},
            headers=h,
        ),
        client.post(f"/api/b1/runs/{run_id}/analyze", headers=h),
        client.patch(
            f"/api/b1/items/{whisky}/selection", json={"final_label": "irrelevant"}, headers=h
        ),
        client.patch(f"/api/b1/matches/{whisky}/C001", json={"final_matched": False}, headers=h),
        client.patch(f"/api/b1/items/{whisky}/extracted", json={"maker": "가상 회사"}, headers=h),
        client.post(f"/api/b1/runs/{run_id}/law", headers=h),
    ):
        assert res.status_code == 409, res.text
        assert "마감 풀기" in res.json()["detail"]
    sel = repo.get_selection(whisky)
    assert sel is not None and sel.final_label is None  # 바뀌지 않음


def test_opening_closed_week_keeps_judgement(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """마감한 주를 열어도(다시 판단) 그때 판단 그대로. 지운 고객사도 숨기지 않고 이름으로 알린다."""
    h = auth_headers
    run_id = _run(client, h)
    whisky = _item(client, h, run_id, "위스키")
    before = repo.list_matches_for_item(whisky)
    assert any(m.customer_id == "C001" for m in before)
    _close(run_id)

    real = customers_mod.load_customers
    # A사를 지움 (마감 뒤에 키워드·고객사를 바꾼 상황)
    monkeypatch.setattr(
        customers_mod, "load_customers", lambda: [c for c in real() if c.customer_id != "C001"]
    )
    res = client.post(f"/api/b1/runs/{run_id}/rejudge", headers=h).json()
    assert res == {"checked": 0, "changed": 0}
    assert repo.list_matches_for_item(whisky) == before

    rows = client.get(f"/api/b1/runs/{run_id}/matches", headers=h).json()
    a = next(r for r in rows if r["item_id"] == whisky and r["customer_id"] == "C001")
    assert a["customer_name"] == "삭제된 고객사(C001)"


def test_closed_week_law_customers_frozen(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """법령 고객사는 볼 때마다 다시 판단하지만, 마감한 주는 마감 전 마지막 값을 쓴다."""
    run_id = client.post(
        "/api/core/runs", json={"reference_date": "2026-11-25"}, headers=auth_headers
    ).json()["id"]
    law = LawChange(id="law:virtual-1", law_name="가상 고시", kind="행정규칙")
    a = CustomerMatch(
        item_id=law.id,
        customer_id="C001",
        ai_matched=True,
        rule=MatchRule.food_type_only,
        confidence=Confidence.medium,
        reason="가상 후보",
    )
    monkeypatch.setattr(law_customers, "judge_law", lambda _law, _cs: [a.model_copy()])
    assert [m.customer_id for m in law_customers.matches(run_id, law, [])] == ["C001"]  # 열린 주
    _close(run_id)

    monkeypatch.setattr(law_customers, "judge_law", lambda _law, _cs: [])  # 마감 뒤 키워드 바꿈
    assert [m.customer_id for m in law_customers.matches(run_id, law, [])] == ["C001"]
