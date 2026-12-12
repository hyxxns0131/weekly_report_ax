"""연결 설정 (C-01). 실제 외부 서버는 부르지 않는다(가짜 응답)."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.connections import service

FAKE_KEY = "sb_publishable_test_not_real"


def test_list_needs_login(client: TestClient) -> None:
    assert client.get("/api/core/connections").status_code == 401


def test_list_all(client: TestClient, auth_headers: dict[str, str]) -> None:
    r = client.get("/api/core/connections", headers=auth_headers)
    assert r.status_code == 200
    ids = [c["id"] for c in r.json()]
    assert ids == [
        "ai",
        "supabase_read",
        "supabase_write",
        "google_drive",
        "gmail",
        "law_api",
        "data_go_kr",
    ]


def test_missing_setting_test_says_why(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # PC의 실제 .env에 LAW_API_OC가 있어도 "키 없음"을 확인하도록 비운다 (LSH PR #31 요청)
    monkeypatch.setenv("LAW_API_OC", "")
    get_settings.cache_clear()
    r = client.post("/api/core/connections/law_api/test", headers=auth_headers).json()
    assert r["state"] == "no_key"
    assert r["last_test"]["ok"] is False and "LAW_API_OC" in r["last_test"]["message"]


def test_supabase_read_ok_and_key_hidden(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", FAKE_KEY)
    get_settings.cache_clear()

    def fake_get(url: str, **_: object) -> httpx.Response:
        return httpx.Response(200, json=[], request=httpx.Request("GET", url))

    monkeypatch.setattr(service.httpx, "get", fake_get)
    r = client.post("/api/core/connections/supabase_read/test", headers=auth_headers)
    body = r.json()
    assert body["state"] == "ok" and body["state_label"] == "연결됨"
    assert FAKE_KEY not in r.text
    listed = client.get("/api/core/connections", headers=auth_headers)
    assert FAKE_KEY not in listed.text


def test_supabase_bad_key(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", FAKE_KEY)
    get_settings.cache_clear()

    def fake_get(url: str, **_: object) -> httpx.Response:
        return httpx.Response(401, json={}, request=httpx.Request("GET", url))

    monkeypatch.setattr(service.httpx, "get", fake_get)
    body = client.post("/api/core/connections/supabase_read/test", headers=auth_headers).json()
    assert body["state"] == "error" and "키가 맞지 않습니다" in body["last_test"]["message"]


def test_unknown_id(client: TestClient, auth_headers: dict[str, str]) -> None:
    assert client.post("/api/core/connections/nope/test", headers=auth_headers).status_code == 422


FAKE_DATA_KEY = "data_go_kr_test_not_real"


def test_data_go_kr_ok_and_bad_key(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """공공데이터포털(12-10 LSH, KHW OK): 공휴일 API 1번만, 키 값은 돌려주지 않는다."""
    monkeypatch.setenv("DATA_GO_KR_SERVICE_KEY", FAKE_DATA_KEY)
    get_settings.cache_clear()
    url = "/api/core/connections/data_go_kr/test"

    def ok_get(u: str, **_: object) -> httpx.Response:
        return httpx.Response(200, json={"response": {}}, request=httpx.Request("GET", u))

    monkeypatch.setattr(service.httpx, "get", ok_get)
    r = client.post(url, headers=auth_headers)
    assert r.json()["state"] == "ok" and FAKE_DATA_KEY not in r.text

    def bad_get(u: str, **_: object) -> httpx.Response:
        xml = (
            "<OpenAPI_ServiceResponse>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</OpenAPI_ServiceResponse>"
        )
        return httpx.Response(200, text=xml, request=httpx.Request("GET", u))

    monkeypatch.setattr(service.httpx, "get", bad_get)
    body = client.post(url, headers=auth_headers).json()
    assert body["state"] == "error" and "활용신청" in body["last_test"]["message"]


def test_data_go_kr_missing_key(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATA_GO_KR_SERVICE_KEY", "")
    get_settings.cache_clear()
    r = client.post("/api/core/connections/data_go_kr/test", headers=auth_headers).json()
    assert r["state"] == "no_key" and "DATA_GO_KR_SERVICE_KEY" in r["last_test"]["message"]


# ── 드라이브 검사: 저장 권한(drive 전체)·저장 폴더 편집 권한까지 (12/12) ─────────────


class _DriveCall:
    def __init__(self, result: object) -> None:
        self.result = result

    def execute(self) -> object:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class _DriveFiles:
    def __init__(self, folders: dict[str, object]) -> None:
        self.folders = folders  # 폴더 ID → capabilities 또는 오류

    def list(self, **_: object) -> _DriveCall:
        return _DriveCall({"files": []})

    def get(self, fileId: str, **_: object) -> _DriveCall:  # noqa: N803 (구글 API 인자 이름)
        return _DriveCall(self.folders[fileId])


def _fake_drive(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object, scopes: list[str], folders: dict[str, object]
) -> None:
    import json
    from pathlib import Path

    import googleapiclient.discovery

    token = Path(str(tmp_path)) / "token.json"
    token.write_text(json.dumps({"scopes": scopes, "account": "a@example.com"}), encoding="utf-8")
    monkeypatch.setenv("GOOGLE_TOKEN_FILE", str(token))
    monkeypatch.setenv("DRIVE_CUSTOMERS_FOLDER_ID", "cust")
    monkeypatch.setenv("DRIVE_REPORTS_FOLDER_ID", "")
    get_settings.cache_clear()
    monkeypatch.setattr(service, "_google_creds", lambda scopes=None: object())
    files = _DriveFiles(folders)
    svc = type("Svc", (), {"files": lambda self: files})()
    monkeypatch.setattr(googleapiclient.discovery, "build", lambda *a, **k: svc)


def test_drive_check_ok_with_full_drive_and_editor(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object
) -> None:
    from app.core import gmail_client

    _fake_drive(
        monkeypatch,
        tmp_path,
        gmail_client.SCOPES,
        {"cust": {"capabilities": {"canAddChildren": True}}},
    )
    assert "읽기·저장 권한 확인" in service._check_drive()


def test_drive_check_old_token_says_login_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object
) -> None:
    """다시 로그인 전 옛 토큰(drive.file): 저장 전에 연결 설정에서 미리 알려 준다."""
    from app.core import gmail_client

    old = [gmail_client.DRIVE_READ, gmail_client.DRIVE_FILE, gmail_client.GMAIL_COMPOSE]
    _fake_drive(monkeypatch, tmp_path, old, {"cust": {"capabilities": {"canAddChildren": True}}})
    with pytest.raises(service.CheckFailed, match="다시 로그인"):
        service._check_drive()


def test_drive_check_viewer_folder_says_share_as_editor(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object
) -> None:
    from app.core import gmail_client

    _fake_drive(
        monkeypatch,
        tmp_path,
        gmail_client.SCOPES,
        {"cust": {"capabilities": {"canAddChildren": False}}},
    )
    with pytest.raises(service.CheckFailed, match="고객사 폴더.*편집자"):
        service._check_drive()


def test_drive_check_unshared_folder_counts_as_not_editable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object
) -> None:
    import httplib2
    from googleapiclient.errors import HttpError

    from app.core import gmail_client

    err = HttpError(httplib2.Response({"status": 404}), b"{}")
    _fake_drive(monkeypatch, tmp_path, gmail_client.SCOPES, {"cust": err})
    with pytest.raises(service.CheckFailed, match="고객사 폴더"):
        service._check_drive()
