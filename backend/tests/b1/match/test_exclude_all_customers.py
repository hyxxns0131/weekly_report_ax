"""관련 항목에서 고객사를 모두 제외하면 무관, 다시 넣으면 관련 (12-04 사용자 결정)."""

from fastapi.testclient import TestClient

from tests.b1.classify.test_by_customer import CSV


def test_exclude_all_customers_makes_item_irrelevant(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    client.post(
        f"/api/b1/runs/{run_id}/upload",
        json={"source": "impfood_unfit", "kind": "csv", "content": CSV},
        headers=h,
    )
    client.post(f"/api/b1/runs/{run_id}/analyze", headers=h)
    items = client.get(f"/api/b1/runs/{run_id}/items", headers=h).json()
    ids = {i["raw"]["title"].split()[-1]: i["raw"]["id"] for i in items}
    whisky, cookie = ids["위스키"], ids["쿠키"]
    client.patch(f"/api/b1/items/{cookie}/selection", json={"final_label": "irrelevant"}, headers=h)
    # 담당자가 관련으로 확정한 뒤에도 고객사를 모두 빼면 무관이 된다
    client.patch(f"/api/b1/items/{whisky}/selection", json={"final_label": "relevant"}, headers=h)
    mine = [
        m
        for m in client.get(f"/api/b1/runs/{run_id}/matches", headers=h).json()
        if m["item_id"] == whisky
    ]
    assert mine
    for m in mine:
        client.patch(
            f"/api/b1/matches/{whisky}/{m['customer_id']}",
            json={"final_matched": False},
            headers=h,
        )

    def label() -> str:
        items = client.get(f"/api/b1/runs/{run_id}/items", headers=h).json()
        sel = next(i for i in items if i["raw"]["id"] == whisky)["selection"]
        return sel["final_label"] or sel["ai_label"]

    assert label() == "irrelevant"
    res = client.get(f"/api/b1/runs/{run_id}/result", headers=h).json()
    assert all(i["raw"]["id"] != whisky for i in res["items"])  # 메일로 가지 않음

    # 고객사를 다시 넣으면 관련으로 돌아온다
    client.patch(
        f"/api/b1/matches/{whisky}/{mine[0]['customer_id']}",
        json={"final_matched": True},
        headers=h,
    )
    assert label() == "relevant"


def test_exclude_all_on_review_needed_moves_to_irrelevant(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """검토 필요 카드에서 후보 고객사를 빼면 무관, 무관에서 고객사를 넣으면 관련 (12-04)."""
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    client.post(
        f"/api/b1/runs/{run_id}/upload",
        json={"source": "impfood_unfit", "kind": "csv", "content": CSV},
        headers=h,
    )
    client.post(f"/api/b1/runs/{run_id}/analyze", headers=h)
    items = client.get(f"/api/b1/runs/{run_id}/items", headers=h).json()
    cookie = next(i for i in items if "쿠키" in i["raw"]["title"])["raw"]["id"]
    # 담당자가 검토 필요로 직접 정해 둔 경우도 같다
    client.patch(
        f"/api/b1/items/{cookie}/selection", json={"final_label": "review_needed"}, headers=h
    )
    mine = [
        m
        for m in client.get(f"/api/b1/runs/{run_id}/matches", headers=h).json()
        if m["item_id"] == cookie
    ]
    assert mine
    for m in mine:
        client.patch(
            f"/api/b1/matches/{cookie}/{m['customer_id']}", json={"final_matched": False}, headers=h
        )

    def label() -> str:
        items = client.get(f"/api/b1/runs/{run_id}/items", headers=h).json()
        sel = next(i for i in items if i["raw"]["id"] == cookie)["selection"]
        return sel["final_label"] or sel["ai_label"]

    assert label() == "irrelevant"
    client.patch(
        f"/api/b1/matches/{cookie}/{mine[0]['customer_id']}",
        json={"final_matched": True},
        headers=h,
    )
    assert label() == "relevant"
