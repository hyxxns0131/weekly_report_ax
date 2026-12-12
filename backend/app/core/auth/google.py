"""구글 계정으로 로그인 (C-08, 12/10 SAMC 6번 "구글 계정 로그인 + Gmail 임시보관함, 일단 구현").

흐름 (화면은 정적 파일이라 구글이 서버로 돌려보낸다):
1. 화면 [Google 계정으로 로그인] → GET /auth/google/start → 구글 로그인 주소
2. 구글 로그인·동의 → 구글이 GET /auth/google/callback 으로 돌려보냄
   → 계정이 GOOGLE_LOGIN_EMAILS에 있으면 받은 권한을 token.json에 저장하고
     (드라이브·Gmail이 이것을 씀) 1분짜리 일회용 번호를 붙여 로그인 화면으로 돌려보낸다.
     로그인 표는 주소에 싣지 않는다.
3. 로그인 화면이 POST /auth/google/finish {code} 로 로그인 표를 받는다.

- 허용 계정은 .env의 GOOGLE_LOGIN_EMAILS (지금은 하나, 쉼표로 여럿).
  다른 계정은 token.json을 건드리지 않는다.
- 동의 화면(prompt=consent)을 매번 띄워 refresh token을 새로 받는다. 구글 앱이 '테스트 중'이면
  refresh token이 7일 뒤 풀리는데, 로그인할 때마다 새로 받으므로 매일 쓰면 풀리지 않는다.
- 데스크톱 앱 OAuth 클라이언트라 돌아올 주소(127.0.0.1·localhost)는
  구글 콘솔에 따로 등록하지 않는다.
- 기다리는 로그인·일회용 번호는 서버 메모리에만 둔다(서버를 다시 켜면 다시 누르면 된다).
"""

import base64
import json
import logging
import os
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode, urlsplit

from app.core import gmail_client
from app.core.auth import service
from app.core.config import get_settings

# 사람이 일부 권한을 끄고 동의해도 오류 대신 받은 권한만 저장한다
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

log = logging.getLogger(__name__)

EMAIL_SCOPE = "https://www.googleapis.com/auth/userinfo.email"
LOGIN_SCOPES: list[str] = ["openid", EMAIL_SCOPE, *gmail_client.SCOPES]
PENDING_SEC = 600  # 구글 로그인 창을 열어 두는 최대 시간
CODE_SEC = 60  # 일회용 번호 유효 시간

# 화면 문구 (로그인 화면이 ?google_error=<키> 로 받아 보여 준다)
ERRORS: dict[str, str] = {
    "not_allowed": (
        "등록되지 않은 구글 계정이에요. 프로그램에 등록한 구글 계정으로 로그인해 주세요."
    ),
    "denied": "구글 로그인을 취소했어요.",
    "expired": "로그인 시간이 지났어요. 다시 눌러 주세요.",
    "failed": "구글 로그인에 실패했어요. 잠시 뒤 다시 해 주세요.",
}
MISSING_NOTICE = (
    "구글 동의 화면에서 일부 권한을 끄셨어요. "
    "드라이브 저장(다른 PC가 만든 고객사 등록 파일 포함)이나 Gmail 임시보관함 저장이 "
    "안 될 수 있어요. "
    "로그아웃한 뒤 다시 로그인해 모든 칸에 동의해 주세요."
)


class GoogleLoginError(Exception):
    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


@dataclass
class _Pending:
    verifier: str | None
    redirect_uri: str
    return_to: str
    created: float


@dataclass
class _Done:
    token: str
    username: str
    expires_at: int
    notice: str | None
    created: float


_pending: dict[str, _Pending] = {}
_codes: dict[str, _Done] = {}


def _sweep() -> None:
    now = time.time()
    for k in [k for k, v in _pending.items() if now - v.created > PENDING_SEC]:
        _pending.pop(k, None)
    for k in [k for k, v in _codes.items() if now - v.created > CODE_SEC]:
        _codes.pop(k, None)


def _flow(redirect_uri: str, verifier: str | None = None) -> Any:
    from google_auth_oauthlib.flow import Flow

    s = get_settings()
    config = gmail_client.client_config()
    kwargs: dict[str, Any] = {"scopes": LOGIN_SCOPES, "redirect_uri": redirect_uri}
    if verifier is None:
        kwargs["autogenerate_code_verifier"] = True
    else:
        kwargs["code_verifier"] = verifier
    if config is not None:
        return Flow.from_client_config(config, **kwargs)
    if s.google_credentials_file.exists():
        return Flow.from_client_secrets_file(str(s.google_credentials_file), **kwargs)
    raise GoogleLoginError("failed")


def allowed_return(return_to: str, api_origin: str) -> bool:
    """돌아갈 화면 주소가 우리 화면인지 (CORS_ORIGINS 또는 서버와 같은 주소, exe)."""
    parts = urlsplit(return_to)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return False
    origin = f"{parts.scheme}://{parts.netloc}"
    return origin in get_settings().cors_origins or origin == api_origin.rstrip("/")


def start(redirect_uri: str, return_to: str) -> str:
    """구글 로그인 주소를 만든다."""
    _sweep()
    flow = _flow(redirect_uri)
    emails = get_settings().google_login_emails
    extra: dict[str, str] = {"login_hint": emails[0]} if len(emails) == 1 else {}
    url, state = flow.authorization_url(access_type="offline", prompt="consent", **extra)
    _pending[state] = _Pending(
        verifier=flow.code_verifier,
        redirect_uri=redirect_uri,
        return_to=return_to,
        created=time.time(),
    )
    return str(url)


def _email_of(id_token: str) -> tuple[str, bool]:
    """구글 토큰 창구에서 TLS로 바로 받은 id_token이라 서명 검사 없이 내용만 읽는다(OIDC 허용)."""
    body = id_token.split(".")[1]
    data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    return str(data.get("email", "")).lower(), bool(data.get("email_verified"))


def granted_scopes(scope: object) -> list[str]:
    """구글이 실제로 준 권한. 토큰 응답의 scope는 글(공백으로 나눔)이나 목록(oauthlib)으로 온다."""
    if isinstance(scope, str):
        return scope.split()
    if isinstance(scope, (list, tuple, set)):
        return [str(x) for x in scope]
    return []


def exchange(code: str, entry: _Pending) -> tuple[str, dict[str, Any]]:
    """구글 일회용 code → (구글 주소, token.json에 쓸 내용). 테스트는 이 함수를 바꿔 끼운다."""
    flow = _flow(entry.redirect_uri, entry.verifier)
    flow.fetch_token(code=code)
    raw: dict[str, Any] = dict(flow.oauth2session.token)
    email, verified = _email_of(str(raw.get("id_token", "")))
    if not verified:
        raise GoogleLoginError("not_allowed")
    creds = flow.credentials
    granted = granted_scopes(raw.get("scope")) or list(creds.scopes or [])
    info: dict[str, Any] = json.loads(creds.to_json())
    info["scopes"] = granted
    return email, info


def _save_token(info: dict[str, Any]) -> None:
    path = get_settings().google_token_file
    if not info.get("refresh_token") and path.exists():
        # 구글이 refresh token을 다시 주지 않으면 전에 받은 것을 그대로 둔다
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("refresh_token"):
            info["refresh_token"] = old["refresh_token"]
    path.write_text(json.dumps(info), encoding="utf-8")


def callback(state: str, code: str | None, error: str | None) -> str:
    """구글이 돌려보낸 뒤: 돌아갈 화면 주소(+일회용 번호 또는 오류 키)를 돌려준다."""
    _sweep()
    entry = _pending.pop(state, None)
    if entry is None:
        raise GoogleLoginError("expired")
    sep = "&" if "?" in entry.return_to else "?"
    try:
        if error or not code:
            raise GoogleLoginError("denied")
        email, info = exchange(code, entry)
        if email not in get_settings().google_login_emails:
            raise GoogleLoginError("not_allowed")
        info["account"] = email  # 연결 설정 화면에 "○○ 계정"으로 보인다
        _save_token(info)
        # drive 전체가 있으면 drive.readonly 칸을 꺼도 읽기가 된다 (gmail_client.IMPLIES)
        ok = gmail_client.has_scopes(info.get("scopes") or [], gmail_client.SCOPES)
        notice = None if ok else MISSING_NOTICE
        token, expires_at = service.issue_token(email)
        one_time = secrets.token_urlsafe(16)
        _codes[one_time] = _Done(token, email, expires_at, notice, time.time())
        return f"{entry.return_to}{sep}{urlencode({'google_code': one_time})}"
    except GoogleLoginError as e:
        return f"{entry.return_to}{sep}{urlencode({'google_error': e.key})}"
    except Exception as e:  # 구글 통신 오류 등: 화면에 이유 키만 넘긴다
        # 원인을 찾을 수 있게 오류 종류만 로그에 남긴다.
        # 오류 글에는 토큰·code가 섞일 수 있어 글은 남기지 않는다.
        log.warning("구글 로그인 실패: %s", type(e).__name__)
        return f"{entry.return_to}{sep}{urlencode({'google_error': 'failed'})}"


def fallback_return(api_origin: str) -> str:
    """기다리던 로그인 기록이 없을 때(서버를 다시 켰거나 10분이 지남) 돌아갈 로그인 화면 주소.

    화면 주소(CORS_ORIGINS 첫 번째)가 있으면 그쪽, 없으면 서버와 같은 주소(exe)의 /login/.
    """
    origins = get_settings().cors_origins
    base = origins[0] if origins else api_origin
    return f"{base.rstrip('/')}/login/"


def finish(one_time: str) -> _Done:
    _sweep()
    done = _codes.pop(one_time, None)
    if done is None:
        raise GoogleLoginError("expired")
    return done
