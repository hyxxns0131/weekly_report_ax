"""B2-06 API: 정답 목록 → 검증 실행 → 저장된 결과 읽기. 시험용 DB, 가상 자료만."""

import pytest
from fastapi.testclient import TestClient

from app.b2_mail import input as b2_input
from app.b2_mail.evaluate import golden
from app.core.config import REPO_ROOT


@pytest.fixture
def demo_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    """source=sample이 demo_week.json(가상 14건)을 읽게 한다."""
    monkeypatch.setattr(b2_input, "SAMPLE", REPO_ROOT / "samples" / "b1_output" / "demo_week.json")


def _run(client: TestClient, h: dict[str, str]) -> int:
    res = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h)
    run_id: int = res.json()["id"]
    return run_id


def test_weeks_list_has_period_dates(client: TestClient, auth_headers: dict[str, str]) -> None:
    rows = client.get("/api/b2/eval/weeks", headers=auth_headers).json()
    virtual = next(r for r in rows if r["id"] == "2026-11w4-virtual")
    assert virtual["period_start"] == "2026-11-16"
    assert virtual["period_end"] == "2026-11-22"
    assert virtual["virtual"] is True
    assert virtual["item_count"] == 5


def test_run_and_read_back(
    client: TestClient, auth_headers: dict[str, str], demo_sample: None
) -> None:
    h = auth_headers
    run_id = _run(client, h)
    assert client.get(f"/api/b2/runs/{run_id}/eval", headers=h).json() is None
    res = client.post(
        "/api/b2/eval?source=sample",
        json={"run_id": run_id, "golden_week": "2026-11w4-virtual"},
        headers=h,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["selection_recall"] == 0.8
    assert len(body["items"]) == 5  # 항목별 판정은 응답에 담긴다
    assert body["extraction"]

    saved = client.get(f"/api/b2/runs/{run_id}/eval", headers=h).json()
    assert saved["golden_week"] == "2026-11w4-virtual"
    assert saved["match_precision"] == 0.8
    assert saved["missed_items"] == body["missed_items"]
    assert "items" not in saved  # 저장 칸이 없는 상세는 저장되지 않는다


def test_unknown_golden_is_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    run_id = _run(client, auth_headers)
    res = client.post(
        "/api/b2/eval?source=sample",
        json={"run_id": run_id, "golden_week": "no-such-week"},
        headers=auth_headers,
    )
    assert res.status_code == 404
    assert "SAMC" in res.json()["detail"]


def test_empty_folder_lists_nothing(tmp_path: object, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(golden, "PAST", tmp_path)
    assert golden.list_info() == []
    assert golden.find("2026-11w4-virtual") is None


def test_needs_login(client: TestClient) -> None:
    assert client.get("/api/b2/eval/weeks").status_code == 401
