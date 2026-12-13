"""구글 계정으로 로그인 (C-08, 12/10 SAMC 6번). 구글 서버는 부르지 않는다.

주고받기(exchange)는 가짜로 바꿔 끼운다.
가짜 주소·가짜 클라이언트 값만 쓴다. 실제 .env·token.json은 읽지 않는다.
"""

import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app.core import gmail_client
from app.core.auth import google
from app.core.config import get_settings

ALLOWED = "staff@example.com"
LOGIN_PAGE = "http://localhost:3000/login/"


@pytest.fixture
def g(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """구글 로그인을 켠 상태. 돌려주는 값 = 이 테스트의 token.json 자리."""
    token = tmp_path / "token.json"
    monkeypatch.setenv("GOOGLE_LOGIN_EMAILS", f" {ALLOWED.upper()} ")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "fake-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "fake-secret")
    monkeypatch.setenv("GOOGLE_TOKEN_FILE", str(token))
    get_settings.cache_clear()
    google._pending.clear()
    google._codes.clear()
    return token


def _fake_exchange(
    monkeypatch: pytest.MonkeyPatch, email: str, scopes: list[str], refresh: str | None = "r1"
) -> None:
    def fake(code: str, entry: Any) -> tuple[str, dict[str, Any]]:
        assert code == "google-code"
        info = {"token": "access", "refresh_token": refresh, "scopes": scopes}
        return email, info

    monkeypatch.setattr(google, "exchange", fake)


def _start(client: TestClient) -> str:
    res = client.get("/api/core/auth/google/start", params={"return_to": LOGIN_PAGE})
    assert res.status_code == 200
    url = res.json()["url"]
    q = parse_qs(urlsplit(url).query)
    assert url.startswith("https://accounts.google.com/")
    assert q["redirect_uri"][0].endswith("/api/core/auth/google/callback")
    assert q["login_hint"] == [ALLOWED] and q["prompt"] == ["consent"]
    assert q["access_type"] == ["offline"] and "code_challenge" in q
    return q["state"][0]


def _callback(client: TestClient, state: str, **extra: str) -> dict[str, list[str]]:
    params = {"state": state, **extra}
    res = client.get("/api/core/auth/google/callback", params=params, follow_redirects=False)
    assert res.status_code == 303
    target = res.headers["location"]
    assert target.startswith(LOGIN_PAGE)
    return parse_qs(urlsplit(target).query)


def test_options_say_what_to_show(client: TestClient, g: Path) -> None:
    assert client.get("/api/core/auth/options").json() == {"google": True, "admin": True}


def test_google_login_whole_way(
    client: TestClient, g: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_exchange(monkeypatch, ALLOWED, ["openid", *gmail_client.SCOPES])
    q = _callback(client, _start(client), code="google-code")
    one_time = q["google_code"][0]
    res = client.post("/api/core/auth/google/finish", json={"code": one_time})
    assert res.status_code == 200
    body = res.json()
    assert body["username"] == ALLOWED and body["notice"] is None
    me = client.get("/api/core/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.json() == {"username": ALLOWED}
    saved = json.loads(g.read_text(encoding="utf-8"))
    assert saved["refresh_token"] == "r1" and gmail_client.GMAIL_COMPOSE in saved["scopes"]
    # 일회용 번호는 한 번만
    again = client.post("/api/core/auth/google/finish", json={"code": one_time})
    assert again.status_code == 401


def test_other_account_is_refused_and_token_untouched(
    client: TestClient, g: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    g.write_text('{"refresh_token": "old"}', encoding="utf-8")
    _fake_exchange(monkeypatch, "someone@example.com", gmail_client.SCOPES)
    q = _callback(client, _start(client), code="google-code")
    assert q == {"google_error": ["not_allowed"]}
    assert json.loads(g.read_text(encoding="utf-8")) == {"refresh_token": "old"}


def test_cancel_and_unknown_state(client: TestClient, g: Path) -> None:
    q = _callback(client, _start(client), error="access_denied")
    assert q == {"google_error": ["denied"]}
    # 기다리던 기록이 없으면(서버 재시작·10분 지남) 오류 글 대신 로그인 화면으로 돌려보낸다
    assert _callback(client, "nope", code="x") == {"google_error": ["expired"]}


def test_google_failure_logs_kind_only(
    client: TestClient, g: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """구글 통신 오류: 화면엔 failed, 로그엔 오류 종류만(오류 글에 섞인 값은 남기지 않음)."""

    def boom(code: str, entry: Any) -> tuple[str, dict[str, Any]]:
        raise RuntimeError("secret-value-in-message")

    monkeypatch.setattr(google, "exchange", boom)
    with caplog.at_level("WARNING", logger=google.__name__):
        q = _callback(client, _start(client), code="google-code")
    assert q == {"google_error": ["failed"]}
    assert "RuntimeError" in caplog.text and "secret-value-in-message" not in caplog.text


def test_missing_scopes_notice_and_keep_refresh(
    client: TestClient, g: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """일부 권한을 끄면 안내, 구글이 refresh token을 안 주면 전에 받은 것을 둔다."""
    g.write_text('{"refresh_token": "old"}', encoding="utf-8")
    _fake_exchange(monkeypatch, ALLOWED, [gmail_client.DRIVE_READ], refresh=None)
    q = _callback(client, _start(client), code="google-code")
    body = client.post("/api/core/auth/google/finish", json={"code": q["google_code"][0]}).json()
    assert "일부 권한" in body["notice"]
    assert json.loads(g.read_text(encoding="utf-8"))["refresh_token"] == "old"


def test_full_drive_without_readonly_box_has_no_notice(
    client: TestClient, g: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """drive 전체가 있으면 drive.readonly 칸을 꺼도 모자라지 않다 (12/12)."""
    scopes = ["openid", gmail_client.DRIVE, gmail_client.GMAIL_COMPOSE]
    _fake_exchange(monkeypatch, ALLOWED, scopes)
    q = _callback(client, _start(client), code="google-code")
    body = client.post("/api/core/auth/google/finish", json={"code": q["google_code"][0]}).json()
    assert body["notice"] is None


def test_unchecking_full_drive_gives_notice(
    client: TestClient, g: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """drive 전체 칸만 끄면(읽기·Gmail은 켬) 다른 PC 파일 저장이 안 되니 안내한다."""
    scopes = ["openid", gmail_client.DRIVE_READ, gmail_client.GMAIL_COMPOSE]
    _fake_exchange(monkeypatch, ALLOWED, scopes)
    q = _callback(client, _start(client), code="google-code")
    body = client.post("/api/core/auth/google/finish", json={"code": q["google_code"][0]}).json()
    assert "일부 권한" in body["notice"]


def test_return_to_must_be_our_screen(client: TestClient, g: Path) -> None:
    res = client.get("/api/core/auth/google/start", params={"return_to": "https://evil.example/"})
    assert res.status_code == 400


def test_google_off_without_emails(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_LOGIN_EMAILS", "")
    get_settings.cache_clear()
    assert client.get("/api/core/auth/options").json()["google"] is False
    res = client.get("/api/core/auth/google/start", params={"return_to": LOGIN_PAGE})
    assert res.status_code == 503


def test_email_from_id_token() -> None:
    import base64

    body = base64.urlsafe_b64encode(b'{"email":"Staff@Example.com","email_verified":true}')
    assert google._email_of(f"x.{body.decode().rstrip('=')}.y") == ("staff@example.com", True)


def test_granted_scopes_list_or_text() -> None:
    """구글 토큰 응답의 scope는 목록이나 글로 온다. 따옴표 붙은 이름이 저장되면 안 된다."""
    want = ["openid", gmail_client.GMAIL_COMPOSE]
    assert google.granted_scopes(want) == want
    assert google.granted_scopes(" ".join(want)) == want
    assert google.granted_scopes(None) == []
