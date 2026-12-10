"""로그인 엔드포인트 (C-08).

로그인 없이 부를 수 있는 것: login(관리자, 비상용)·options·
google/start·google/callback·google/finish.
구글 계정 로그인이 기본이다 (core/auth/google.py, 12/10 SAMC 6번).
"""

from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.core.auth import google, service
from app.core.auth.deps import current_token, require_login
from app.core.config import get_settings

router = APIRouter(prefix="/auth", tags=["core: auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    token: str
    username: str
    expires_at: int
    notice: str | None = None  # 구글 로그인에서 일부 권한을 끈 경우 등 안내


class LoginOptions(BaseModel):
    google: bool  # 구글 계정 로그인 버튼을 보일지 (.env에 허용 계정·구글 클라이언트가 있을 때)
    admin: bool  # 관리자 로그인(비상용)을 쓸 수 있는지


class GoogleStart(BaseModel):
    url: str


class GoogleFinish(BaseModel):
    code: str


class Me(BaseModel):
    username: str


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest) -> LoginResponse:
    try:
        ok = service.check_credentials(body.username, body.password)
    except service.LoginNotConfiguredError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=".env에 ADMIN_USERNAME, ADMIN_PASSWORD, AUTH_SECRET_KEY를 채워 주세요.",
        ) from e
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="아이디 또는 비밀번호가 맞지 않습니다.",
        )
    token, expires_at = service.issue_token(body.username)
    return LoginResponse(token=token, username=body.username, expires_at=expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    _: Annotated[str, Depends(require_login)],
    token: Annotated[str | None, Depends(current_token)],
) -> None:
    if token:
        service.revoke_token(token)


@router.get("/me", response_model=Me)
def me(username: Annotated[str, Depends(require_login)]) -> Me:
    return Me(username=username)


# ── 구글 계정 로그인 (12/10 SAMC 6번) ─────────────────────────
@router.get("/options", response_model=LoginOptions)
def options() -> LoginOptions:
    s = get_settings()
    return LoginOptions(google=s.google_login_configured, admin=s.login_configured)


@router.get("/google/start", response_model=GoogleStart)
def google_start(return_to: str, request: Request) -> GoogleStart:
    """구글 로그인 주소. return_to = 로그인을 마치고 돌아갈 화면 주소 (우리 화면만)."""
    if not get_settings().google_login_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=".env에 GOOGLE_LOGIN_EMAILS, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, "
            "AUTH_SECRET_KEY를 채워 주세요.",
        )
    api_origin = str(request.base_url).rstrip("/")
    if not google.allowed_return(return_to, api_origin):
        raise HTTPException(status_code=400, detail="돌아갈 화면 주소가 올바르지 않습니다.")
    redirect_uri = str(request.url_for("google_callback"))
    try:
        return GoogleStart(url=google.start(redirect_uri, return_to))
    except google.GoogleLoginError as e:
        raise HTTPException(status_code=503, detail=google.ERRORS[e.key]) from e


@router.get("/google/callback", name="google_callback", include_in_schema=False)
def google_callback(
    request: Request, state: str = "", code: str | None = None, error: str | None = None
) -> RedirectResponse:
    """구글이 돌려보내는 곳. 로그인 화면으로 다시 보낸다(일회용 번호 또는 오류 키)."""
    try:
        target = google.callback(state, code, error)
    except google.GoogleLoginError as e:
        # 기다리던 기록이 없음(서버 재시작·10분 지남): 오류 글 대신 로그인 화면으로 돌려보낸다
        base = google.fallback_return(str(request.base_url))
        target = f"{base}?{urlencode({'google_error': e.key})}"
    return RedirectResponse(target, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/google/finish", response_model=LoginResponse)
def google_finish(body: GoogleFinish) -> LoginResponse:
    """일회용 번호 → 로그인 표 (한 번만, 1분 안)."""
    try:
        done = google.finish(body.code)
    except google.GoogleLoginError as e:
        raise HTTPException(status_code=401, detail=google.ERRORS[e.key]) from e
    return LoginResponse(
        token=done.token, username=done.username, expires_at=done.expires_at, notice=done.notice
    )
