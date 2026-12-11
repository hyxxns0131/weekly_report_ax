"""법제처 결과를 출처 줄(수집 기록 law_api)에 남기기 (12-12 KHW). 법령·번호는 모두 가상이다.

- 성공: '✔ 수집' + 이번 주 법령 건수
- 실패: 법제처에서 한 건도 못 받고 법제처 오류가 있으면 '✖ 수집 실패' (등록 IP·OC 문제)
- Supabase만 실패: 법제처는 정상이라 '수집' (법제처 실패로 보이지 않게)
- 데모: 늘 '수집'
기록이 남아 있어서 화면을 다시 열어도(새로고침) 같은 상태가 보인다.
"""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b1_select.law import drive_upload, law_api
from app.b1_select.law import service as law_service
from app.core.config import get_settings
from app.core.schema import LawChange

VERIFY_FAIL = "법제처 API: 사용자 정보 검증 실패. 등록 IP·OC 확인 필요"


def _run(client: TestClient, h: dict[str, str]) -> int:
    # 보고 기간 11/14(토)~11/20(금)
    res = client.post("/api/core/runs", json={"reference_date": "2026-11-18"}, headers=h)
    return int(res.json()["id"])


def _law_row(client: TestClient, h: dict[str, str], run_id: int) -> dict[str, Any]:
    rows = client.get(f"/api/b1/runs/{run_id}/sources", headers=h).json()
    return next(r for r in rows if r["source"] == "law_api")


def _use_api(
    monkeypatch: pytest.MonkeyPatch,
    api: list[LawChange],
    api_error: str = "",
    supabase_error: str = "",
) -> None:
    """법제처·Supabase·드라이브를 가짜로 바꾼다 (네트워크 없이)."""
    # 설정은 한 번 읽으면 기억해 두므로(lru_cache) 환경 변수 대신 이 파일이 보는 설정만 바꾼다
    with_oc = get_settings().model_copy(update={"law_api_oc": "test-oc"})
    monkeypatch.setattr(law_service, "get_settings", lambda: with_oc)
    # tests/b1/conftest.py가 법령을 데모로 바꿔 두므로 이 시험에서는 실제 모드(auto)로 되돌린다
    auto = {**law_service.law_source(), "mode": "auto"}
    monkeypatch.setattr(law_service, "law_source", lambda: auto)

    def fake_api(_lo: date, _hi: date, errors: list[str]) -> list[LawChange]:
        if api_error:
            errors.append(api_error)
        return api

    def fake_supabase(errors: list[str]) -> list[LawChange]:
        if supabase_error:
            errors.append(supabase_error)
        return []

    monkeypatch.setattr(law_service, "_from_law_api", fake_api)
    monkeypatch.setattr(law_service, "_from_supabase", fake_supabase)
    monkeypatch.setattr(drive_upload, "save", lambda *_a, **_k: "")


def _new_law() -> LawChange:
    return LawChange(
        id="law:test-1",
        law_name="가상 고시",
        number="제2026-000호(가상)",
        promulgated_at=date(2026, 11, 18),
        effective_at=date(2026, 11, 18),
    )


def test_success_shows_collected(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_api(monkeypatch, [_new_law()])
    run_id = _run(client, auth_headers)
    body = client.post(f"/api/b1/runs/{run_id}/law", headers=auth_headers).json()
    assert body["failed"] is False
    row = _law_row(client, auth_headers, run_id)
    assert row["status"] == "ok"
    assert row["count"] == 1
    assert row["name"] == "법제처 법령·고시 개정"


def test_verify_failure_stays_failed(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_api(monkeypatch, [], api_error=VERIFY_FAIL)
    run_id = _run(client, auth_headers)
    body = client.post(f"/api/b1/runs/{run_id}/law", headers=auth_headers).json()
    assert body["failed"] is True
    # 화면을 다시 열어도(출처 상태를 다시 읽어도) 실패가 남아 있다
    row = _law_row(client, auth_headers, run_id)
    assert row["status"] == "failed"
    assert "검증 실패" in row["message"]
    # 다시 받아 성공하면 '수집'으로 바뀐다
    _use_api(monkeypatch, [_new_law()])
    client.post(f"/api/b1/runs/{run_id}/law", headers=auth_headers)
    assert _law_row(client, auth_headers, run_id)["status"] == "ok"


def test_supabase_error_alone_is_not_law_failure(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """법제처는 정상(이번 주 0건)인데 Supabase 읽기만 실패: 법제처 실패로 보이면 안 된다."""
    _use_api(monkeypatch, [], supabase_error="Supabase pub_law_change: 연결 실패")
    run_id = _run(client, auth_headers)
    body = client.post(f"/api/b1/runs/{run_id}/law", headers=auth_headers).json()
    assert body["failed"] is False
    row = _law_row(client, auth_headers, run_id)
    assert row["status"] == "ok"
    assert "Supabase" in row["message"]  # 오류는 마우스를 올리면 보인다


def test_demo_is_collected(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    no_oc = get_settings().model_copy(update={"law_api_oc": ""})  # 아이디 없음 → 데모
    monkeypatch.setattr(law_service, "get_settings", lambda: no_oc)

    def no_network(*_: object, **__: object) -> object:
        raise AssertionError("데모 모드에서는 법제처 API를 부르지 않는다")

    monkeypatch.setattr(law_api, "search_admrul", no_network)
    run_id = _run(client, auth_headers)
    body = client.post(f"/api/b1/runs/{run_id}/law", headers=auth_headers).json()
    assert body["failed"] is False
    assert _law_row(client, auth_headers, run_id)["status"] == "ok"
