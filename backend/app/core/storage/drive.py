"""구글 드라이브 읽기·보관 (C-04). 고객사 실제 목록은 드라이브에서만 읽는다.

- 읽기는 drive.readonly, 올리기(upload_file·ensure_folder)는 drive 전체 권한(12/12~,
  다른 PC가 만든 파일도 고침). 다시 로그인 전 옛 토큰은 drive.file로 올린다
  (gmail_client.drive_write_scope).
  인증은 core/gmail_client.py.
- 실패하면 구글이 준 이유(reason)를 보고 사람이 할 일을 알려 준다(explain): 다시 로그인 /
  폴더 편집 공유 / 잠시 뒤 다시 / 용량 등. 일시 오류(429·5xx·속도 제한 403)는 저절로 다시 시도한다.
- 내려받은 파일은 `DATA_DIR/drive_cache/`에 (파일 ID, 수정 시각)으로 저장한다.
  드라이브에서 파일이 바뀌면 수정 시각이 달라져 새로 받고, 안 바뀌면 캐시를 쓴다.
"""

import io
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.core.config import get_settings
from app.core.gmail_client import (
    DRIVE_FILE,
    DRIVE_READ,
    RELOGIN_FOR_DRIVE,
    drive_write_scope,
    get_credentials,
)

FOLDER = "application/vnd.google-apps.folder"
SHEET = "application/vnd.google-apps.spreadsheet"
DOC = "application/vnd.google-apps.document"
# 구글 문서 → 내보낼 형식
EXPORT = {SHEET: ("text/csv", ".csv"), DOC: ("text/plain", ".txt")}
FIELDS = "nextPageToken, files(id, name, mimeType, modifiedTime, webViewLink)"
FILE_FIELDS = "id, name, mimeType, modifiedTime, webViewLink"


class DriveError(Exception):
    pass


class DriveFile(BaseModel):
    id: str
    name: str
    mime_type: str
    modified_time: str
    web_view_link: str | None = None
    path: str  # 폴더 기준 상대 경로 (하위 폴더/파일명)


def _service(write: bool = False) -> Any:
    from googleapiclient.discovery import build

    scopes = [DRIVE_READ, drive_write_scope()] if write else [DRIVE_READ]
    return build("drive", "v3", credentials=get_credentials(scopes), cache_discovery=False)


RETRIES = 3  # 일시 오류(429·5xx·속도 제한 403)일 때 googleapiclient가 저절로 다시 시도하는 횟수

# 구글 오류 이유(reason) → 사람이 할 일. https://developers.google.com/drive/api/guides/handle-errors
SCOPE_REASONS = {
    "insufficientPermissions",
    "insufficientScopes",
    "ACCESS_TOKEN_SCOPE_INSUFFICIENT",
}
RATE_REASONS = {"rateLimitExceeded", "userRateLimitExceeded", "sharingRateLimitExceeded"}
SHARE_HINT = (
    "지금 로그인한 구글 계정에 이 폴더·파일의 편집 권한이 없습니다. 폴더 주인에게 "
    "드라이브에서 이 폴더를 지금 계정과 '편집자'로 공유해 달라고 해 주세요"
    "(뷰어·댓글 작성자는 저장 불가)."
)


def error_reasons(e: Exception) -> set[str]:
    """HttpError 본문에서 구글이 준 이유(reason) 글을 모은다. 못 읽으면 빈 집합."""
    import json

    raw = getattr(e, "content", b"")
    try:
        data = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else str(raw))
    except (ValueError, UnicodeDecodeError):
        return set()
    err = data.get("error") if isinstance(data, dict) else None
    if not isinstance(err, dict):
        return set()
    out: set[str] = set()
    for item in err.get("errors") or []:
        if isinstance(item, dict) and item.get("reason"):
            out.add(str(item["reason"]))
    for item in err.get("details") or []:
        if isinstance(item, dict) and item.get("reason"):
            out.add(str(item["reason"]))
    if isinstance(err.get("status"), str):
        out.add(err["status"])
    return out


def explain(e: Exception, write: bool = True) -> str:
    """드라이브 오류를 사람이 할 일로 바꾼다. 토큰·파일 내용은 넣지 않는다.

    write=False(읽기)면 403·404를 "공유돼 있는지"로 안내한다(읽기는 뷰어 공유로 충분).
    """
    status = getattr(e, "status_code", None) or getattr(getattr(e, "resp", None), "status", None)
    reasons = error_reasons(e)
    if status == 401:
        return "구글 로그인이 풀렸습니다. 오른쪽 위 [로그아웃] 뒤 다시 로그인해 주세요."
    if "appNotAuthorizedToFile" in reasons:
        return RELOGIN_FOR_DRIVE
    if reasons & SCOPE_REASONS:
        return f"구글 로그인 권한이 모자랍니다. {RELOGIN_FOR_DRIVE}"
    if reasons & RATE_REASONS or status == 429:
        return "구글 드라이브 요청이 잠깐 많았습니다. 1~2분 뒤 다시 해 주세요."
    if "storageQuotaExceeded" in reasons:
        return "드라이브 저장 공간이 가득 찼습니다. 폴더 주인 계정의 드라이브 용량을 확인해 주세요."
    if "domainPolicy" in reasons:
        return (
            "회사 구글 관리자 설정이 이 프로그램의 드라이브 사용을 막고 있습니다. "
            "회사 구글 관리자에게 확인해 주세요."
        )
    if not write and status in (403, 404):
        return (
            "폴더·파일을 읽지 못했습니다. .env의 폴더 ID가 맞는지, "
            "그 폴더가 지금 구글 계정과 공유돼 있는지 확인해 주세요."
        )
    if status == 403:
        # 이유를 못 읽었거나 insufficientFilePermissions·forbidden 등: 옛 토큰이면 로그인부터
        if drive_write_scope() == DRIVE_FILE:
            return f"{RELOGIN_FOR_DRIVE} 다시 로그인해도 안 되면: {SHARE_HINT}"
        return SHARE_HINT
    if status == 404:
        return (
            "폴더·파일을 찾지 못했습니다. .env의 폴더 ID가 맞는지, "
            "그 폴더가 지금 구글 계정과 공유돼 있는지 확인해 주세요."
        )
    if isinstance(status, int) and status >= 500:
        return "구글 드라이브 서버가 잠시 응답하지 않습니다. 잠시 뒤 다시 해 주세요."
    return "폴더 ID·공유(편집 권한)를 확인해 주세요."


def list_folder(folder_id: str, recursive: bool = True) -> list[DriveFile]:
    """폴더 안 파일 목록(휴지통 제외). 하위 폴더까지 읽는다."""
    from googleapiclient.errors import HttpError

    svc = _service()
    out: list[DriveFile] = []
    stack: list[tuple[str, str]] = [(folder_id, "")]
    try:
        while stack:
            fid, prefix = stack.pop()
            token: str | None = None
            while True:
                res = (
                    svc.files()
                    .list(
                        q=f"'{fid}' in parents and trashed = false",
                        fields=FIELDS,
                        orderBy="modifiedTime desc",
                        pageSize=200,
                        pageToken=token,
                        supportsAllDrives=True,
                        includeItemsFromAllDrives=True,
                    )
                    .execute(num_retries=RETRIES)
                )
                for f in res.get("files", []):
                    path = f"{prefix}{f['name']}"
                    if f["mimeType"] == FOLDER:
                        if recursive:
                            stack.append((f["id"], f"{path}/"))
                        continue
                    out.append(
                        DriveFile(
                            id=f["id"],
                            name=f["name"],
                            mime_type=f["mimeType"],
                            modified_time=f["modifiedTime"],
                            web_view_link=f.get("webViewLink"),
                            path=path,
                        )
                    )
                token = res.get("nextPageToken")
                if not token:
                    break
    except HttpError as e:
        msg = f"드라이브 폴더 읽기 실패({e.status_code}): {explain(e, write=False)}"
        raise DriveError(msg) from e
    return out


def _cache_dir() -> Path:
    d = get_settings().data_dir / "drive_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def fetch_bytes(f: DriveFile) -> bytes:
    """파일 내용. 구글 시트는 CSV(첫 시트), 구글 문서는 텍스트로 받는다. 수정 시각 기준 캐시."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaIoBaseDownload

    stamp = re.sub(r"[^0-9A-Za-z]", "", f.modified_time)
    ext = EXPORT[f.mime_type][1] if f.mime_type in EXPORT else Path(f.name).suffix
    cached = _cache_dir() / f"{f.id}_{stamp}{ext}"
    if cached.exists():
        return cached.read_bytes()
    svc = _service()
    try:
        if f.mime_type in EXPORT:
            req = svc.files().export_media(fileId=f.id, mimeType=EXPORT[f.mime_type][0])
        else:
            req = svc.files().get_media(fileId=f.id, supportsAllDrives=True)
        buf = io.BytesIO()
        dl = MediaIoBaseDownload(buf, req)
        done = False
        while not done:
            _, done = dl.next_chunk(num_retries=RETRIES)
    except HttpError as e:
        raise DriveError(
            f"드라이브 파일 받기 실패({e.status_code}): {f.path}. {explain(e, write=False)}"
        ) from e
    for old in _cache_dir().glob(f"{f.id}_*"):
        old.unlink(missing_ok=True)
    cached.write_bytes(buf.getvalue())
    return buf.getvalue()


def _q(text: str) -> str:
    """드라이브 검색식 안 작은따옴표·역슬래시 처리."""
    return text.replace("\\", "\\\\").replace("'", "\\'")


def _find(svc: Any, parent_id: str, name: str, folder: bool) -> dict[str, Any] | None:
    kind = f"mimeType = '{FOLDER}'" if folder else f"mimeType != '{FOLDER}'"
    res = (
        svc.files()
        .list(
            q=f"'{parent_id}' in parents and name = '{_q(name)}' and {kind} and trashed = false",
            fields=FIELDS,
            orderBy="modifiedTime desc",  # 같은 이름이 여럿이면 가장 최근 것 (list_folder와 같게)
            pageSize=1,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        )
        .execute(num_retries=RETRIES)
    )
    files: list[dict[str, Any]] = res.get("files", [])
    return files[0] if files else None


def ensure_folder(parent_id: str, name: str) -> str:
    """parent_id 아래 name 폴더 ID. 없으면 만든다 (예: 주차별 폴더 "2026년 11월 4주차")."""
    from googleapiclient.errors import HttpError

    if not parent_id:
        raise DriveError("보관 폴더 ID가 비어 있습니다. .env의 DRIVE_REPORTS_FOLDER_ID 확인")
    svc = _service(write=True)
    try:
        found = _find(svc, parent_id, name, folder=True)
        if found:
            return str(found["id"])
        made = (
            svc.files()
            .create(
                body={"name": name, "mimeType": FOLDER, "parents": [parent_id]},
                fields="id",
                supportsAllDrives=True,
            )
            .execute(num_retries=RETRIES)
        )
    except HttpError as e:
        raise DriveError(f"드라이브 폴더 만들기 실패({e.status_code}): {name}. {explain(e)}") from e
    return str(made["id"])


def _restrict(svc: Any, file_id: str, reason: str | None) -> None:
    """드라이브 잠금(읽기 전용) 걸기(reason 있음)·풀기(None)."""
    rule: dict[str, Any] = {"readOnly": True, "reason": reason} if reason else {"readOnly": False}
    svc.files().update(
        fileId=file_id, body={"contentRestrictions": [rule]}, supportsAllDrives=True
    ).execute(num_retries=RETRIES)


def _relock_quietly(svc: Any, file_id: str, reason: str) -> None:
    """내용 바꾸기가 끝내 실패했을 때 옛 내용 그대로 다시 잠근다 (#151 리뷰).

    다시 잠그기까지 실패하면 원래 오류(올리기 실패)를 그대로 알리는 게 중요해서 여기서는 삼킨다.
    그때도 [다시 저장]이 성공하면 다시 잠긴다.
    """
    try:
        _restrict(svc, file_id, reason)
    except Exception:  # noqa: BLE001 (원래 오류를 가리지 않게)
        pass


LOCK_WAIT_SEC = (1.0, 2.0, 4.0)  # 잠금을 푼 직후 드라이브가 늦게 반영할 때 다시 시도할 간격


def _update_media(svc: Any, file_id: str, data: bytes, mime_type: str, retry: bool) -> Any:
    """파일 내용 바꾸기. retry=True면 403(잠금 풀림이 아직 반영 안 됨)일 때 잠깐 기다려 다시 한다.

    12/10 실제 드라이브에서 잠금을 푼 바로 뒤 올리기가 403으로 한 번 실패했다(다음엔 바로 됨).
    """
    import time

    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaIoBaseUpload

    waits = LOCK_WAIT_SEC if retry else ()
    for i in range(len(waits) + 1):
        media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mime_type, resumable=False)
        try:
            return (
                svc.files()
                .update(
                    fileId=file_id, media_body=media, fields=FILE_FIELDS, supportsAllDrives=True
                )
                .execute(num_retries=RETRIES)
            )
        except HttpError as e:
            if e.status_code != 403 or i == len(waits):
                raise
            time.sleep(waits[i])
    raise AssertionError("unreachable")


def upload_file(
    folder_id: str,
    name: str,
    content: bytes | str,
    mime_type: str = "text/plain",
    replace: bool = False,
    as_doc: bool = False,
    lock: str | None = None,
) -> DriveFile:
    """folder_id 폴더에 파일을 올린다. str은 UTF-8로 올린다.

    replace=True면 같은 이름 파일(이 프로그램이 올린 것)을 새 내용으로 바꾸고, 없으면 새로 만든다.
    as_doc=True면 드라이브가 구글 문서로 바꿔 저장한다(HTML을 올리면 표·링크·굵은 글씨가 그대로).
    lock(이유 글)을 주면 올린 파일에 드라이브 '잠금(읽기 전용)'을 건다.
    바꿀 때는 잠깐 풀고 다시 건다.
    실수로 고치는 것을 막는 용도라 주인은 드라이브에서 직접 풀 수 있다(고친 흔적은 버전 기록에).
    """
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaIoBaseUpload

    if not folder_id:
        raise DriveError("보관 폴더 ID가 비어 있습니다. .env의 DRIVE_REPORTS_FOLDER_ID 확인")
    data = content.encode("utf-8") if isinstance(content, str) else content
    media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mime_type, resumable=False)
    svc = _service(write=True)
    try:
        old = _find(svc, folder_id, name, folder=False) if replace else None
        if old:
            if lock:
                _restrict(svc, old["id"], None)
                try:
                    f = _update_media(svc, old["id"], data, mime_type, retry=True)
                except Exception:
                    _relock_quietly(svc, old["id"], lock)
                    raise
            else:
                f = _update_media(svc, old["id"], data, mime_type, retry=False)
        else:
            f = (
                svc.files()
                .create(
                    body={"name": name, "parents": [folder_id]}
                    | ({"mimeType": DOC} if as_doc else {}),
                    media_body=media,
                    fields=FILE_FIELDS,
                    supportsAllDrives=True,
                )
                .execute(num_retries=RETRIES)
            )
        if lock:
            _restrict(svc, f["id"], lock)
    except HttpError as e:
        raise DriveError(f"드라이브 올리기 실패({e.status_code}): {name}. {explain(e)}") from e
    return DriveFile(
        id=f["id"],
        name=f["name"],
        mime_type=f["mimeType"],
        modified_time=f["modifiedTime"],
        web_view_link=f.get("webViewLink"),
        path=f["name"],
    )
