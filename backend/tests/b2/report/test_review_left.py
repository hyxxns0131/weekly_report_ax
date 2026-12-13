"""b1 결과가 409(자료 선별에 '검토 필요'가 남음, b1 #86)일 때.

문구를 그대로 넘기고, 화면이 [보고서 조립]·[메일 초안 만들기]를 잠글 수 있게 한다.
"""

from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.b2_mail import input as b2_input

MSG = (
    "자료 선별에 '검토 필요' 3건이 남아 있습니다. "
    "담당자가 관련/무관으로 모두 정한 뒤에 메일 탭으로 넘어갑니다."
)


def _fake_httpx(monkeypatch: pytest.MonkeyPatch, status: int, body: Any) -> None:
    def fake(url: str, **_: Any) -> httpx.Response:
        return httpx.Response(status, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(b2_input.httpx, "get", fake)


def test_409_keeps_b1_message(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_httpx(monkeypatch, 409, {"detail": MSG})
    with pytest.raises(b2_input.B1Unavailable) as e:
        b2_input.load_selection(1, None)
    assert e.value.status_code == 409
    assert str(e.value) == MSG  # "(409)" 숫자가 아니라 b1 문구 그대로


def test_409_without_detail_has_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_httpx(monkeypatch, 409, {})
    with pytest.raises(b2_input.B1Unavailable) as e:
        b2_input.load_selection(1, None)
    assert e.value.status_code == 409 and "검토 필요" in str(e.value)


def test_other_error_stays_502(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_httpx(monkeypatch, 500, {"detail": "x"})
    with pytest.raises(b2_input.B1Unavailable) as e:
        b2_input.load_selection(1, None)
    assert e.value.status_code == 502 and "(500)" in str(e.value)


def _review_left(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(path: str, token: str | None) -> Any:
        raise b2_input.B1Unavailable(MSG, status_code=409)

    monkeypatch.setattr(b2_input, "_get", fake_get)


def _run(client: TestClient, h: dict[str, str]) -> int:
    run_id: int = client.post(
        "/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h
    ).json()["id"]
    return run_id


def test_report_and_drafts_return_409_with_message(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = _run(client, auth_headers)
    _review_left(monkeypatch)
    for path in (f"/api/b2/runs/{run_id}/report", f"/api/b2/runs/{run_id}/drafts"):
        res = client.post(path, headers=auth_headers)
        assert res.status_code == 409, path
        assert res.json()["detail"] == MSG


def test_ready_blocks_only_on_409(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = _run(client, auth_headers)
    url = f"/api/b2/runs/{run_id}/report/ready"
    _review_left(monkeypatch)
    assert client.get(url, headers=auth_headers).json() == {
        "blocked": True,
        "message": MSG,
        "built": False,
    }

    def down(path: str, token: str | None) -> Any:
        raise b2_input.B1Unavailable("b1 결과를 읽지 못했습니다 (500)")

    # b1이 꺼져 있으면 잠그지 않는다 (조립 때 오류 칸에 보여 줌)
    monkeypatch.setattr(b2_input, "_get", down)
    assert client.get(url, headers=auth_headers).json() == {
        "blocked": False,
        "message": None,
        "built": False,
    }
    # 샘플은 늘 쓸 수 있다
    assert client.get(url + "?source=sample", headers=auth_headers).json()["blocked"] is False
    # 한 번 조립하면 built=True (화면 버튼 이름이 [보고서 재조립]으로, 12/9 KHW)
    client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=auth_headers)
    assert client.get(url + "?source=sample", headers=auth_headers).json()["built"] is True
