"""고객사 드라이브 연결 상태 (12-12 KHS 요청 2).

고객사 화면 위에 드라이브 폴더 이름(ID 끝 4자리), 마지막으로 받은 시각, 못 올린 화주 수를 보이고,
대기·실패면 원인(폴더 없음·권한 없음·로그인 안 됨)을 빨간 경고로 보인다.
PC마다 폴더가 다른 것을 바로 알 수 있게 하려는 것이다. 폴더 ID 전체는 보이지 않는다(끝 4자리만).
"""

import time

from pydantic import BaseModel

CAUSES = {
    "no_folder": "드라이브 고객사 폴더가 설정되지 않았어요 (.env DRIVE_CUSTOMERS_FOLDER_ID)",
    "not_found": "폴더를 찾을 수 없어요. 폴더 ID가 맞는지, 이 구글 계정에 공유됐는지 확인해 주세요",
    "no_permission": "이 구글 계정은 드라이브 파일을 고칠 권한이 없어요 (다른 계정이 만든 파일)",
    "not_logged_in": "구글 로그인이 안 됐거나 만료됐어요. 구글 계정으로 다시 로그인해 주세요",
    "other": "드라이브에 접속하지 못했어요",
}
NAME_SEC = 300
_names: dict[str, tuple[float, str | None]] = {}


class DriveState(BaseModel):
    folder_name: str | None = None  # 못 읽으면 None
    folder_tail: str = ""  # 폴더 ID 끝 4자리
    cause: str = ""  # CAUSES 키, 문제 없으면 빈 글
    cause_text: str = ""


def cause_of(message: str) -> str:
    """오류 글 → 원인 키. 빈 글이면 빈 글."""
    if not message:
        return ""
    m = message.lower()
    if "토큰" in message or "로그인" in message or "token" in m:
        return "not_logged_in"
    if "403" in message or "권한" in message or "insufficient" in m:
        return "no_permission"
    if "404" in message or "찾을 수 없" in message or "not found" in m:
        return "not_found"
    return "other"


def folder_name(folder_id: str) -> str | None:
    """폴더 이름 (5분 기억). 못 읽으면 None."""
    hit = _names.get(folder_id)
    if hit and time.monotonic() - hit[0] < NAME_SEC:
        return hit[1]
    name: str | None = None
    try:
        from googleapiclient.discovery import build

        from app.core.gmail_client import DRIVE_READ, get_credentials

        svc = build("drive", "v3", credentials=get_credentials([DRIVE_READ]), cache_discovery=False)
        meta = svc.files().get(fileId=folder_id, fields="name", supportsAllDrives=True).execute()
        name = str(meta.get("name") or "") or None
    except Exception:  # noqa: BLE001 - 이름은 보조 정보. 원인은 저장 상태 글로 보인다
        name = None
    _names[folder_id] = (time.monotonic(), name)
    return name


def clear() -> None:
    _names.clear()


def state(folder_id: str, problem: str) -> DriveState:
    """problem: 대기·실패 이유 글 (문제 없으면 빈 글)."""
    if not folder_id:
        return DriveState(cause="no_folder", cause_text=CAUSES["no_folder"])
    cause = cause_of(problem)
    return DriveState(
        folder_name=folder_name(folder_id),
        folder_tail=folder_id[-4:],
        cause=cause,
        cause_text=CAUSES.get(cause, "") if cause else "",
    )
