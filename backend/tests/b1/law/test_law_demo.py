"""B1-12·13 법령 개정 데모 (저장된 응답). 법령 번호·날짜·내용은 모두 가상이다."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.b1_select.law import law_api, new_in_force
from app.core.schema import LawChange


def _run(client: TestClient, h: dict[str, str]) -> int:
    # 보고 기간 11/14(토)~11/20(금).
    # 데모: 표시기준 11/18 공포, 기준·규격 11/13 공포(= 지난 마감일, 지난주 회차가 없어 이번 주로)
    res = client.post("/api/core/runs", json={"reference_date": "2026-11-18"}, headers=h)
    return int(res.json()["id"])


def test_demo_law_only_promulgated_this_week(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LAW_API_OC", "")  # 키 없음 + demo 모드 → 그래도 정상 동작

    def no_network(*_: object, **__: object) -> object:
        raise AssertionError("데모 모드에서는 법제처 API를 부르지 않는다")

    monkeypatch.setattr(law_api, "search_admrul", no_network)
    h = auth_headers
    run_id = _run(client, h)
    res = client.post(f"/api/b1/runs/{run_id}/law", headers=h)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["errors"] == []
    assert body["found"] == 2 and body["added"] == 2

    laws = {x["law_name"]: x for x in client.get(f"/api/b1/runs/{run_id}/law", headers=h).json()}
    assert laws["식품등의 표시기준"]["promulgated_at"] == "2026-11-18"
    law = laws["식품의 기준 및 규격"]
    assert law["effective_at"] == "2026-11-20"
    assert law["number"] == "제2026-000호(가상)"
    assert law["source_url"] == "https://example.com/demo/law/DEMO0001"
    assert law["ai_summary"].startswith("[가상 데모]")
    assert law["related_food_types"] == ["냉동새우", "과자"]


def test_pick_only_promulgated_this_week() -> None:
    """12-08 기업 미팅: 이번 주 법령 = 이번 주 공포·고시.
    12-11: 시행일이 가까워도 지난 공포는 안 고른다."""
    start, end = date(2026, 12, 5), date(2026, 12, 11)  # 토~금
    new = LawChange(id="law:new", promulgated_at=date(2026, 12, 8), effective_at=date(2027, 4, 4))
    soon = LawChange(
        id="law:soon", promulgated_at=date(2026, 6, 1), effective_at=date(2026, 12, 20)
    )
    far = LawChange(id="law:far", promulgated_at=date(2026, 6, 1), effective_at=date(2027, 4, 4))
    blank = LawChange(id="law:blank")
    no_prom = LawChange(id="law:no_prom", effective_at=date(2026, 12, 9))  # 공포일 없음 → 시행일로
    picked = new_in_force.pick([new, soon, far, blank, no_prom], start, end)
    assert [c.id for c in picked] == ["law:new", "law:no_prom"]
    assert new_in_force.window(start, end) == (date(2026, 12, 4), end)  # 지난 마감일부터


def test_last_deadline_law_goes_to_this_week_unless_known(monkeypatch: pytest.MonkeyPatch) -> None:
    """12-11: 지난 마감일(12/4) 법령도 받는다. 지난주 회차에 있던 것은 빼고, 없던 것은 이번 주로
    (출처 수집과 같은 규칙, 12-10 SAMC)."""
    from types import SimpleNamespace

    from app.b1_select.law import service as law_service
    from app.b1_select.result import in_period

    start, end = date(2026, 12, 5), date(2026, 12, 11)
    known = LawChange(id="law:known", promulgated_at=date(2026, 12, 4))
    late = LawChange(id="law:late", promulgated_at=date(2026, 12, 4))
    older = LawChange(id="law:older", promulgated_at=date(2026, 12, 3))
    picked = new_in_force.pick([known, late, older], start, end)
    assert [c.id for c in picked] == ["law:known", "law:late"]
    assert in_period(late, "2026-12-05", "2026-12-11")
    assert not in_period(older, "2026-12-05", "2026-12-11")

    runs = [
        SimpleNamespace(id=1, period_end="2026-12-04"),  # 지난주
        SimpleNamespace(id=2, period_end="2026-12-11"),  # 이번 주
    ]
    saved = {1: [known], 2: []}
    monkeypatch.setattr(law_service.local_db, "list_runs", lambda: runs)
    monkeypatch.setattr(law_service.repo, "list_law", lambda run_id: saved[run_id])
    notes: list[str] = []
    kept = law_service.only_after_deadline(2, picked, start, notes)
    assert [c.id for c in kept] == ["law:late"]
    assert notes == ["지난 마감일(12/04) 마감 뒤 법령 1건", "지난주에 넣은 법령 1건 제외"]
