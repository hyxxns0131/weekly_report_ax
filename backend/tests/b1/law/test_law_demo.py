"""B1-12·13 법령 개정 데모 (저장된 응답). 법령 번호·날짜·내용은 모두 가상이다."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.b1_select.law import law_api, new_in_force
from app.core.schema import LawChange


def _run(client: TestClient, h: dict[str, str]) -> int:
    # 보고 기간 11/14(토)~11/20(금).
    # 데모: 표시기준 11/18 공포(새 안내), 기준·규격 11/20 시행(곧 시행)
    res = client.post("/api/core/runs", json={"reference_date": "2026-11-18"}, headers=h)
    return int(res.json()["id"])


def test_demo_law_new_and_upcoming(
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
    assert law["law_name"] == "식품의 기준 및 규격"
    assert law["effective_at"] == "2026-11-20"
    assert law["number"] == "제2026-000호(가상)"
    assert law["source_url"] == "https://example.com/demo/law/DEMO0001"
    assert law["ai_summary"].startswith("[가상 데모]")
    assert law["related_food_types"] == ["냉동새우", "과자"]


def test_pick_new_by_promulgation_and_upcoming_by_effective() -> None:
    """12-08 기업 미팅: 새 안내 = 이번 주 공포·고시, 재안내 후보 = 시행일이 14일 안."""
    start, end = date(2026, 12, 5), date(2026, 12, 11)  # 토~금
    new = LawChange(id="law:new", promulgated_at=date(2026, 12, 8), effective_at=date(2027, 4, 4))
    soon = LawChange(
        id="law:soon", promulgated_at=date(2026, 6, 1), effective_at=date(2026, 12, 20)
    )
    far = LawChange(id="law:far", promulgated_at=date(2026, 6, 1), effective_at=date(2027, 4, 4))
    blank = LawChange(id="law:blank")
    picked = new_in_force.pick([new, soon, far, blank], start, end)
    assert [c.id for c in picked] == ["law:new", "law:soon"]
    assert new_in_force.is_new(new, start, end) and not new_in_force.is_upcoming(new, start, end)
    assert new_in_force.is_upcoming(soon, start, end)
    # 2027-04-04 시행: 3월 말 회차(기간 끝 + 14일 안)에 곧 시행으로 다시 잡힌다
    assert new_in_force.is_upcoming(new, date(2027, 3, 20), date(2027, 3, 26))
    assert not new_in_force.is_upcoming(new, date(2027, 3, 6), date(2027, 3, 12))


def test_watch_brings_back_law_promulgated_long_ago() -> None:
    """공포 2년 뒤 시행이라 법제처 검색 범위를 벗어나도, 기록해 둔 법령은 시행 전에 다시 나온다."""
    from app.b1_select.law import watch

    law = LawChange(
        id="law:long",
        law_name="가상 고시",
        promulgated_at=date(2026, 12, 8),
        effective_at=date(2028, 12, 20),
        final_summary="담당자 요지",
    )
    watch.remember([law])
    assert watch.upcoming(date(2028, 12, 2), date(2028, 12, 8), set())[0].id == "law:long"
    assert watch.upcoming(date(2028, 12, 2), date(2028, 12, 8), {"law:long"}) == []
    assert watch.upcoming(date(2027, 12, 2), date(2027, 12, 8), set()) == []
    # 담당자 요지는 회차 기록에만 둔다
    assert watch.upcoming(date(2028, 12, 2), date(2028, 12, 8), set())[0].final_summary is None
