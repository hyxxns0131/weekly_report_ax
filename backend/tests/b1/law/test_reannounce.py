"""기간 밖 법령 재안내 허용 → 메일 탭 고르기 목록 (12-04)."""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_allowed_out_of_period_law_appears_for_reannounce(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import get_settings
    from app.core.schema import LawChange
    from app.core.storage import repo

    # 허용 기록(data/b1_reannounce.json)을 진짜 data 폴더가 아닌 임시 폴더에 쓴다
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()

    h = auth_headers
    old = client.post("/api/core/runs", json={"reference_date": "2026-11-27"}, headers=h).json()
    new = client.post("/api/core/runs", json={"reference_date": "2026-12-04"}, headers=h).json()
    law = LawChange(
        id="law:t1",
        law_name="가상 고시",
        change_type="일부개정",
        effective_at=date(2026, 11, 26),  # 지난 마감일(11/27) 전날 → 기간 밖
        ai_summary="AI 발췌",
        source_url="https://example.com/law",
    )
    repo.save_law(old["id"], law.model_copy(update={"final_summary": "지난주에 확인한 요지"}))
    repo.save_law(new["id"], law)  # 이번 주 회차: 기간 밖, 확인 기록 없음
    inside = LawChange(id="law:t2", law_name="가상 고시 2", effective_at=date(2026, 12, 2))
    repo.save_law(new["id"], inside)
    base = f"/api/b1/runs/{new['id']}/law"

    assert client.get(f"{base}/reannounce", headers=h).json() == []  # 허용 전에는 안 나옴
    # 기간 안 법령은 허용하지 않는다 ([확인]하면 메일로 감)
    bad = client.put(f"{base}/law:t2/reannounce", json={"allowed": True}, headers=h)
    assert bad.status_code == 409

    res = client.put(f"{base}/law:t1/reannounce", json={"allowed": True}, headers=h)
    assert res.json()["allowed_ids"] == ["law:t1"]
    [item] = client.get(f"{base}/reannounce", headers=h).json()
    assert item["title"] == "「가상 고시」 일부개정 (시행 2026-11-26)"
    assert "# 요약 : 지난주에 확인한 요지" in item["text"]  # 예전 회차에서 확인한 요지
    assert "(확인 필요, 공포·고시 확인 필요, 시행 2026-11-26)" in item["text"]  # 없는 값
    assert "출처: https://example.com/law" in item["text"]
    assert "주요 개정 조항: 확인 필요" in item["text"]  # 조문이 없으면 확인 필요
    # 메일 탭이 자기 양식으로 다시 쓸 수 있게 칸 값도 내려 준다 (없는 값은 None)
    assert item["law_name"] == "가상 고시" and item["change_type"] == "일부개정"
    assert item["number"] is None and item["promulgated_at"] is None and item["articles"] is None
    assert item["effective_at"] == "2026-11-26"
    assert item["summary"] == "지난주에 확인한 요지" and item["ai_summary"] == "AI 발췌"

    client.put(f"{base}/law:t1/reannounce", json={"allowed": False}, headers=h)
    assert client.get(f"{base}/reannounce", headers=h).json() == []
