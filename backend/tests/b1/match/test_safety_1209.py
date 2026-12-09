"""12-09 점검: 고객사 판단이 담당자 모르게 지워지거나 남지 않게.
고객사는 가상 샘플(A사 C001, B사 C002)."""

import pytest
from fastapi.testclient import TestClient

from app.b1_select.match import customers as customers_mod
from app.core.storage import repo
from tests.b1.classify.test_by_customer import CSV


def _run(client: TestClient, h: dict[str, str]) -> int:
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    client.post(
        f"/api/b1/runs/{run_id}/upload",
        json={"source": "impfood_unfit", "kind": "csv", "content": CSV},
        headers=h,
    )
    client.post(f"/api/b1/runs/{run_id}/analyze", headers=h)
    return run_id


def _item(client: TestClient, h: dict[str, str], run_id: int, word: str) -> str:
    items = client.get(f"/api/b1/runs/{run_id}/items", headers=h).json()
    return next(i for i in items if word in i["raw"]["title"])["raw"]["id"]


def test_no_customer_list_keeps_matches(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """① 드라이브를 못 읽으면 다시 판단·분석·결과를 멈추고, 있던 판단은 그대로 둔다."""
    h = auth_headers
    run_id = _run(client, h)
    whisky = _item(client, h, run_id, "위스키")
    before = repo.list_matches_for_item(whisky)
    assert any(m.customer_id == "C001" for m in before)

    monkeypatch.setattr(
        customers_mod, "load_error", lambda: "고객사 목록(구글 드라이브)을 읽지 못해"
    )
    monkeypatch.setattr(customers_mod, "_base", lambda: [])  # 계약 고객사가 0곳으로 보임
    from app.b1_select.match import service

    monkeypatch.setattr(service, "load_error", customers_mod.load_error)
    from app.b1_select import pipeline, result

    monkeypatch.setattr(pipeline, "load_error", customers_mod.load_error)

    assert client.post(f"/api/b1/runs/{run_id}/rejudge", headers=h).status_code == 503
    assert client.post(f"/api/b1/runs/{run_id}/analyze", headers=h).status_code == 503
    assert client.get(f"/api/b1/runs/{run_id}/result", headers=h).status_code == 503
    service.match_item(whisky)  # 단건 다시 판단도 지우지 않는다
    assert repo.list_matches_for_item(whisky) == before
    assert result.to_mail(repo.get_selection(whisky))  # 무관으로 바뀌지 않음


def test_deleted_customer_leaves_mail(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """② 담당자가 ✔한 고객사를 지우면 화면·메일 결과에서 빠진다 (DB 값은 남음)."""
    h = auth_headers
    run_id = _run(client, h)
    cookie = _item(client, h, run_id, "쿠키")
    client.patch(f"/api/b1/matches/{cookie}/C002", json={"final_matched": True}, headers=h)
    client.patch(f"/api/b1/items/{cookie}/selection", json={"final_label": "relevant"}, headers=h)

    real = customers_mod.load_customers
    monkeypatch.setattr(
        customers_mod,
        "load_customers",
        lambda: [c for c in real() if c.customer_id != "C002"],  # B사를 지움
    )
    rows = client.get(f"/api/b1/runs/{run_id}/matches", headers=h).json()
    assert all(r["customer_id"] != "C002" for r in rows)
    res = client.get(f"/api/b1/runs/{run_id}/result", headers=h).json()
    assert all(m["customer_id"] != "C002" for i in res["items"] for m in i["matches"])
    assert any(m.customer_id == "C002" for m in repo.list_matches_for_item(cookie))


def test_undo_relevant_reverts_auto_confirm(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """⑤ [관련으로]를 되돌리면 그때 자동 ✔한 고객사는 △로. 담당자가 직접 ✔한 것은 그대로."""
    h = auth_headers
    run_id = _run(client, h)
    cookie = _item(client, h, run_id, "쿠키")
    cands = [m.customer_id for m in repo.list_matches_for_item(cookie) if m.ai_matched]
    assert cands

    client.patch(f"/api/b1/items/{cookie}/selection", json={"final_label": "relevant"}, headers=h)
    assert all(m.final_matched is True for m in repo.list_matches_for_item(cookie) if m.ai_matched)
    client.patch(
        f"/api/b1/items/{cookie}/selection", json={"final_label": "review_needed"}, headers=h
    )
    assert all(m.final_matched is None for m in repo.list_matches_for_item(cookie) if m.ai_matched)

    # 다시 관련 → 그중 하나를 담당자가 직접 ✔ → 되돌려도 그 하나는 남는다
    client.patch(f"/api/b1/items/{cookie}/selection", json={"final_label": "relevant"}, headers=h)
    mine = cands[0]
    client.patch(f"/api/b1/matches/{cookie}/{mine}", json={"final_matched": True}, headers=h)
    client.patch(
        f"/api/b1/items/{cookie}/selection", json={"final_label": "review_needed"}, headers=h
    )
    kept = {m.customer_id: m.final_matched for m in repo.list_matches_for_item(cookie)}
    assert kept[mine] is True


def test_any_pending_customer_holds_card(client: TestClient, auth_headers: dict[str, str]) -> None:
    """③ A사 ✔ + B사 △ → 카드 전체가 검토 필요, 메일 탭 잠김.
    B사를 무관으로 → A사만 메일로. B사를 관련으로 → A사·B사 둘 다 메일로."""
    h = auth_headers
    run_id = _run(client, h)
    cookie = _item(client, h, run_id, "쿠키")  # B사(C002) △: 과자, 원산지 다름
    client.patch(f"/api/b1/matches/{cookie}/C001", json={"final_matched": True}, headers=h)

    sel = repo.get_selection(cookie)
    assert (sel.final_label or sel.ai_label) == "review_needed"  # A사 ✔여도 B사 △라서
    assert client.get(f"/api/b1/runs/{run_id}/result", headers=h).status_code == 409

    # B사를 무관으로 → 카드는 관련, 메일에는 A사만
    client.patch(f"/api/b1/matches/{cookie}/C002", json={"final_matched": False}, headers=h)
    sel = repo.get_selection(cookie)
    assert (sel.final_label or sel.ai_label) == "relevant"
    res = client.get(f"/api/b1/runs/{run_id}/result", headers=h)
    assert res.status_code == 200
    item = next(i for i in res.json()["items"] if i["raw"]["id"] == cookie)
    on = {m["customer_id"] for m in item["matches"] if m["final_matched"] is True}
    assert on == {"C001"}

    # B사를 다시 관련으로 → A사·B사 둘 다
    client.patch(f"/api/b1/matches/{cookie}/C002", json={"final_matched": True}, headers=h)
    res = client.get(f"/api/b1/runs/{run_id}/result", headers=h).json()
    item = next(i for i in res["items"] if i["raw"]["id"] == cookie)
    on = {m["customer_id"] for m in item["matches"] if m["final_matched"] is True}
    assert on == {"C001", "C002"}
