"""법령 개정 → 관련 고객사 (12-07). 고객사는 가상 샘플(A사 C001 = 위스키 등)이다."""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_law_customers_ai_staff_and_mail(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import get_settings
    from app.core.schema import LawChange
    from app.core.storage import repo

    # 담당자 값(data/b1_law_customers.json)을 임시 폴더에 쓴다
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()

    h = auth_headers
    run = client.post("/api/core/runs", json={"reference_date": "2026-12-04"}, headers=h).json()
    inside = LawChange(
        id="law:w1",
        law_name="가상 주류 표시 고시",
        effective_at=date(2026, 12, 2),
        ai_summary="위스키 등 증류주의 표시 기준을 바꾼다.",
    )
    # 재안내 후보: 예전에 공포, 시행일이 14일 안 (12-08 공포일 기준)
    outside = LawChange(
        id="law:w2",
        law_name="가상 옛 고시",
        promulgated_at=date(2026, 6, 1),
        effective_at=date(2026, 12, 10),
    )
    repo.save_law(run["id"], inside)
    repo.save_law(run["id"], outside)
    base = f"/api/b1/runs/{run['id']}/law"

    # AI 후보: 요지에 '위스키' → A사(C001), 늘 검토 필요
    rows = client.get(f"{base}/matches", headers=h).json()
    a = next(r for r in rows if r["item_id"] == "law:w1" and r["customer_id"] == "C001")
    assert a["ai_matched"] and a["confidence"] == "medium" and a["final_matched"] is None
    assert a["customer_name"] == "A사"

    # AI 후보(△)뿐이면 검토 필요 → 메일로 안 감 (12-08: 요지 확인이 아니라 고객사로 정함)
    assert client.get(f"{base}/customers", headers=h).json() == {}

    # 후보를 [✔ 넣기] → 관련 → 메일로 가는 법령
    client.put(
        f"{base}/law:w1/customers", json={"customer_ids": ["C001"], "matched": True}, headers=h
    )
    assert client.get(f"{base}/customers", headers=h).json()["law:w1"] == ["C001"]

    # 담당자 [제외] → 빠짐, 다른 고객사 [+ 추가] → 들어감
    client.put(
        f"{base}/law:w1/customers", json={"customer_ids": ["C001"], "matched": False}, headers=h
    )
    res = client.put(
        f"{base}/law:w1/customers", json={"customer_ids": ["C002"], "matched": True}, headers=h
    )
    assert res.status_code == 200
    added = next(r for r in res.json() if r["customer_id"] == "C002")
    assert added["final_matched"] is True and added["reason"] == "담당자가 직접 추가"
    assert client.get(f"{base}/customers", headers=h).json()["law:w1"] == ["C002"]

    # 기간 밖 법령은 [재안내 허용]해야 메일 목록에 들어감
    client.put(
        f"{base}/law:w2/customers", json={"customer_ids": ["C001"], "matched": True}, headers=h
    )
    assert "law:w2" not in client.get(f"{base}/customers", headers=h).json()
    client.put(f"{base}/law:w2/reannounce", json={"allowed": True}, headers=h)
    assert client.get(f"{base}/customers", headers=h).json()["law:w2"] == ["C001"]

    # 이 회차에 없는 법령
    bad = client.put(
        f"{base}/law:none/customers", json={"customer_ids": [], "matched": True}, headers=h
    )
    assert bad.status_code == 404
