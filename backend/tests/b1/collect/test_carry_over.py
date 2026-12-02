"""같은 주에 실행을 다시 만들면, 이전 실행에서 받은 원문을 새 실행으로 모은다 (누락 방지)."""

from fastapi.testclient import TestClient

from app.core.schema import RawItem, Source
from app.core.storage import repo
from app.core.storage.local_db import now_kst


def _run(client: TestClient, h: dict[str, str], day: str) -> int:
    res = client.post("/api/core/runs", json={"reference_date": day}, headers=h)
    return int(res.json()["id"])


def test_same_week_items_move_to_new_run(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    old = _run(client, h, "2026-11-27")  # 11/23~29
    other_week = _run(client, h, "2026-11-20")  # 11/16~22
    repo.save_raw(
        RawItem(
            id="impfood_unfit:gone",
            run_id=old,
            source=Source.impfood_unfit,
            title="가상 회수 제품 (지금은 출처에서 내려감)",
            body="",
            collected_at=now_kst(),
        )
    )
    new = _run(client, h, "2026-11-29")  # 같은 11/23~29
    client.post(f"/api/b1/runs/{new}/collect", json={"sources": ["mfds_notice"]}, headers=h)
    titles = [i["raw"]["title"] for i in client.get(f"/api/b1/runs/{new}/items", headers=h).json()]
    assert "가상 회수 제품 (지금은 출처에서 내려감)" in titles
    assert repo.list_raw(old) == []  # 한 건이라 옮겨지고, 다른 주 실행은 건드리지 않는다
    assert repo.list_raw(other_week) == []
