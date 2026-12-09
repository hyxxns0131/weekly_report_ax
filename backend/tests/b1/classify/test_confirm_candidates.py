"""B1-08·11 담당자가 항목을 관련으로 정하면 △ 후보 고객사도 확정 (12-09). 고객사는 가상 샘플."""

from fastapi.testclient import TestClient

from tests.b1.classify.test_by_customer import CSV


def test_relevant_by_staff_confirms_candidate_customers(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """검토 필요(△ 고객사 후보)를 담당자가 관련으로 정하면 그 후보 고객사도 확정 (12-09).
    고객사별 요약에 '검토 필요'가 남지 않고, 메일에서도 말없이 빠지지 않는다."""
    from app.core.storage import repo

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
    before = [m for m in repo.list_matches_for_item(cookie) if m.ai_matched]
    assert before and all(m.final_matched is None for m in before)  # △ 후보 (B사)

    client.patch(f"/api/b1/items/{cookie}/selection", json={"final_label": "relevant"}, headers=h)
    after = [m for m in repo.list_matches_for_item(cookie) if m.ai_matched]
    assert after and all(m.final_matched is True for m in after)
    res = client.get(f"/api/b1/runs/{run_id}/result", headers=h)
    assert res.status_code == 200  # 검토 필요 0 → 메일 탭으로
    mail = next(i for i in res.json()["items"] if "쿠키" in i["raw"]["title"])
    assert any(m["final_matched"] is True for m in mail["matches"])


def test_rejudge_does_not_confirm_new_candidates(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """관련으로 정한 뒤에 새로 생긴 △ 후보는 화면을 다시 열어도(rejudge) △로 남는다
    (12-09 KHW 리뷰).
    자동 확정은 담당자가 [관련으로]를 누를 때만."""
    from app.core.storage import repo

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
    client.patch(f"/api/b1/items/{cookie}/selection", json={"final_label": "relevant"}, headers=h)

    # 관련으로 정한 뒤 고객사 키워드가 늘어 생긴 △ 후보 (담당자 판단 전)
    later = next(m for m in repo.list_matches_for_item(cookie) if m.ai_matched)
    repo.save_match(later.model_copy(update={"final_matched": None}))
    client.post(f"/api/b1/runs/{run_id}/rejudge", headers=h)
    now = next(m for m in repo.list_matches_for_item(cookie) if m.customer_id == later.customer_id)
    assert now.final_matched is None
