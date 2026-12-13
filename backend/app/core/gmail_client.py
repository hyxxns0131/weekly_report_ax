"""구글 인증 공통 (Gmail·Drive, C-05). token.json 방식 (기존 도구와 같음).

- 12/10부터: 첫 화면 [Google 계정으로 로그인](core/auth/google.py)이 token.json을 만들고 바꾼다.
  예전 방식(터미널에서 `python -m app.core.gmail_client`)도 남겨 둔다.
- 서버는 브라우저를 띄우지 않는다. 토큰이 없거나 권한이 모자라면 GoogleAuthError로 이유를 알린다.
- 로그인은 SCOPES 전부를 한 번에 받는다. 쓰는 곳은 필요한 권한만 get_credentials(scopes)로 요청한다
  (드라이브 읽기는 DRIVE_READ, 드라이브 저장은 drive_write_scope() = DRIVE(전체, 12/12~),
  Gmail 임시보관함·발송은 GMAIL_COMPOSE). DRIVE는 DRIVE_READ·DRIVE_FILE을 품는다(IMPLIES).
- 권한을 더했으면 token.json을 지우고(또는 그대로 두고) 다시 로그인해야 새 권한이 들어온다.
- OAuth 클라이언트는 .env의 GOOGLE_CLIENT_ID·GOOGLE_CLIENT_SECRET에서 읽는다.
  둘 다 비었으면 예전 방식(GOOGLE_CREDENTIALS_FILE, credentials.json)을 쓴다.
- .env·credentials.json·token.json은 커밋하지 않는다(.gitignore).
"""

import json
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from app.core.config import get_settings

DRIVE_READ = "https://www.googleapis.com/auth/drive.readonly"  # 고객사 목록·법령 자료 읽기
# 드라이브 읽기·저장 전체. 다른 PC(다른 계정)가 처음 만든 파일(보고서용 고객사 등록 등)도 고친다.
# 12/12 LSH 요청: drive.file은 "이 프로그램으로 그 계정이 직접 만든 파일"만 고칠 수 있어서
# 다른 계정이 만든 등록 파일 저장이 403(appNotAuthorizedToFile)으로 막혔다.
DRIVE = "https://www.googleapis.com/auth/drive"
# 예전 저장 권한(12/12 전 로그인). 로그인 때 더는 받지 않지만,
# 다시 로그인하기 전 토큰은 이것만 있다.
DRIVE_FILE = "https://www.googleapis.com/auth/drive.file"
GMAIL_COMPOSE = "https://www.googleapis.com/auth/gmail.compose"  # 임시보관함 저장·발송 (B2-05)
# 로그인 때 받는 권한 전부. 범위를 바꾸면 모든 PC가 한 번 다시 로그인해야 한다.
SCOPES: list[str] = [DRIVE_READ, DRIVE, GMAIL_COMPOSE]
# Gmail 받기(gmail.readonly)는 #72에서 수신 기능을 빼며 함께 뺐다. 예전 토큰에 남아 있어도 문제없다.

# 넓은 권한이 좁은 권한을 품는다: drive 전체가 있으면 drive.readonly·drive.file은 따로 없어도 된다.
# (구글 동의 화면에서 drive.readonly 칸만 끄고 drive를 켜도 읽기·저장 모두 된다)
IMPLIES: dict[str, set[str]] = {DRIVE: {DRIVE_READ, DRIVE_FILE}}

RELOGIN_FOR_DRIVE = (
    "다른 PC(다른 계정)가 만든 드라이브 파일을 고치려면 드라이브 전체 권한이 필요합니다. "
    "오른쪽 위 [로그아웃] 뒤 [Google 계정으로 로그인]으로 다시 로그인하고, 동의 화면에서 "
    "Google Drive '모든 파일 보기·수정·생성·삭제' 칸까지 동의해 주세요."
)

LOGIN_HINT = (
    "오른쪽 위 [로그아웃] 뒤 첫 화면 [Google 계정으로 로그인]으로 다시 로그인해 주세요 "
    "(동의 화면의 모든 칸에 동의)."
)


CLIENT_HINT = (
    "구글 OAuth 클라이언트 정보가 없습니다. .env에 GOOGLE_CLIENT_ID와 GOOGLE_CLIENT_SECRET을 "
    "넣어 주세요(구글 클라우드 → OAuth 클라이언트 ID → 데스크톱 앱). "
    "예전 방식인 credentials.json 파일을 저장소 맨 위 폴더에 두어도 됩니다."
)
AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"


class GoogleAuthError(Exception):
    pass


def client_config() -> dict[str, dict[str, object]] | None:
    """.env의 GOOGLE_CLIENT_ID·SECRET으로 OAuth 클라이언트 정보를 메모리에서 만든다.

    둘 중 하나라도 비면 None → login()은 예전 방식(credentials.json)을 쓴다.
    시크릿 값은 파일·로그에 쓰지 않는다.
    """
    s = get_settings()
    if not (s.google_client_id and s.google_client_secret):
        return None
    return {
        "installed": {
            "client_id": s.google_client_id,
            "client_secret": s.google_client_secret,
            "auth_uri": AUTH_URI,
            "token_uri": TOKEN_URI,
            "redirect_uris": ["http://localhost"],
        }
    }


def expand_scopes(granted: list[str] | set[str] | tuple[str, ...]) -> set[str]:
    """받은 권한 + 그 권한이 품는 좁은 권한 (IMPLIES)."""
    out = set(granted)
    for s in list(out):
        out |= IMPLIES.get(s, set())
    return out


def has_scopes(granted: list[str] | set[str] | tuple[str, ...], need: list[str]) -> bool:
    """need가 모두 들어 있는지. drive 전체는 drive.readonly·drive.file을 품는다."""
    return set(need) <= expand_scopes(granted)


def token_scopes() -> list[str] | None:
    """token.json에 적힌 권한 목록.

    파일이 없거나 못 읽으면 None, 권한 칸이 없으면(아주 옛 토큰) None.
    """
    token = get_settings().google_token_file
    try:
        info = json.loads(token.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    granted = info.get("scopes") if isinstance(info, dict) else None
    if isinstance(granted, str):
        return granted.split()
    if isinstance(granted, list):
        return [str(x) for x in granted]
    return None


def drive_write_scope() -> str:
    """드라이브 저장에 쓸 권한. drive 전체가 있으면 그것, 다시 로그인 전 옛 토큰이면 drive.file.

    옛 토큰(drive.file)도 자기가 만든 파일·새 파일은 올릴 수 있으니 막지 않는다.
    남이 만든 파일에서 막히면 core/storage/drive.py가 RELOGIN_FOR_DRIVE로 알린다.
    """
    granted = token_scopes()
    if granted is not None and DRIVE not in granted and DRIVE_FILE in granted:
        return DRIVE_FILE
    return DRIVE


def get_credentials(scopes: list[str] | None = None) -> Credentials:
    """저장된 token.json을 읽고, 만료됐으면 갱신한다.

    scopes를 안 주면 드라이브 읽기(DRIVE_READ)만 요청한다. 예전 토큰(읽기 권한만)도 그대로 쓴다.
    """
    need = scopes or [DRIVE_READ]
    token = get_settings().google_token_file
    if not token.exists():
        raise GoogleAuthError(f"구글 로그인 토큰({token.name})이 없습니다. {LOGIN_HINT}")
    info = json.loads(token.read_text(encoding="utf-8"))
    granted = info.get("scopes")
    if isinstance(granted, str):
        granted = granted.split()
    if granted is not None and not has_scopes(granted, need):
        missing = ", ".join(sorted(set(need) - expand_scopes(granted)))
        raise GoogleAuthError(f"구글 토큰에 필요한 권한이 없습니다({missing}). 다시 {LOGIN_HINT}")
    # 갱신은 파일에 있는 권한 전체(granted)로 한다. need만으로 갱신하면 새 access token이
    # 그 권한만 갖게 되어, 유효한 1시간 동안 다른 쪽(드라이브↔Gmail) 호출이 403이 난다 (KHW 12/2).
    creds = Credentials.from_authorized_user_info(info, list(granted) if granted else need)
    if creds.valid:
        return creds
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as e:
            raise GoogleAuthError(f"구글 토큰 갱신 실패. {LOGIN_HINT}") from e
        _save_refreshed(token, creds, granted)
        return creds
    raise GoogleAuthError(f"구글 토큰이 유효하지 않습니다. {LOGIN_HINT}")


def _save_refreshed(token: Path, creds: Credentials, granted: list[str] | None) -> None:
    """갱신한 토큰을 저장한다. scopes는 이번 호출에서 요청한 것(need)이 아니라 파일에 원래 있던
    권한 목록을 그대로 남긴다. 그러지 않으면 Gmail만 요청해 갱신했을 때 드라이브 권한이 지워진다."""
    saved = json.loads(creds.to_json())
    if granted is not None:
        saved["scopes"] = list(granted)
    token.write_text(json.dumps(saved), encoding="utf-8")


def login(scopes: list[str] | None = None) -> Credentials:
    """브라우저로 OAuth 로그인 후 token.json 저장. 사람이 터미널에서 한 번 실행한다."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    s = get_settings()
    config = client_config()
    if config is not None:
        flow = InstalledAppFlow.from_client_config(config, scopes or SCOPES)
    elif s.google_credentials_file.exists():
        flow = InstalledAppFlow.from_client_secrets_file(
            str(s.google_credentials_file), scopes or SCOPES
        )
    else:
        raise GoogleAuthError(CLIENT_HINT)
    creds = flow.run_local_server(port=0)
    s.google_token_file.write_text(creds.to_json(), encoding="utf-8")
    return creds


if __name__ == "__main__":
    login()
    print(f"구글 로그인 완료 → {get_settings().google_token_file}")
