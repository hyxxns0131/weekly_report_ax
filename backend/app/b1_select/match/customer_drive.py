"""B1-15 보고서용 고객사 등록을 구글 드라이브에 두고 읽는다 (2026-12-02 기업 미팅).

- 기준 저장소: 고객사 폴더(DRIVE_CUSTOMERS_FOLDER_ID) 바로 아래 FILE_NAME 한 개.
  기구·용기 신고 관리(검역 이력) 파일과 따로 둔다. 이 파일만 읽고 쓴다.
- 이 PC 파일(manual_customers.store_path)은 사본이자 대기열이다. 드라이브에 못 올리면
  pending=True로 두고 다음 저장·[다시 올리기] 때 다시 올린다.
- 고객사 실명은 드라이브와 이 PC에만 둔다. Supabase·GitHub·LLM으로 보내지 않는다 (AGENTS.md 0-3).
"""

import json
from typing import Any

from pydantic import BaseModel

FILE_NAME = "보고서용_고객사_등록.json"
MIME = "application/json"


class DriveResult(BaseModel):
    ok: bool
    message: str = ""
    last_id: int = 0  # 지금까지 쓴 가장 큰 화주 번호 (지운 번호를 다시 쓰지 않게, 12-08)


def _errors() -> tuple[type[Exception], ...]:
    from app.core.gmail_client import GoogleAuthError
    from app.core.storage.drive import DriveError

    return (GoogleAuthError, DriveError)


def pull(folder_id: str) -> tuple[list[dict[str, Any]] | None, DriveResult]:
    """드라이브 파일의 customers 목록. 파일이 없으면 (None, ok)."""
    from app.core.storage import drive

    try:
        files = [f for f in drive.list_folder(folder_id) if f.path == FILE_NAME]  # 폴더 바로 아래
        if not files:
            return None, DriveResult(ok=True, message="드라이브에 등록 파일 없음")
        data = json.loads(drive.fetch_bytes(files[0]).decode("utf-8-sig"))
    except _errors() as e:
        return None, DriveResult(ok=False, message=f"드라이브 읽기 실패: {e}")
    except ValueError:
        return None, DriveResult(ok=False, message=f"드라이브 {FILE_NAME} 형식 오류")
    rows = data.get("customers", []) if isinstance(data, dict) else []
    last = data.get("last_id", 0) if isinstance(data, dict) else 0
    return rows, DriveResult(
        ok=True, message="드라이브에서 읽음", last_id=last if isinstance(last, int) else 0
    )


def push(folder_id: str, rows: list[dict[str, Any]], last_id: int = 0) -> DriveResult:
    from app.core.storage import drive

    body = json.dumps({"last_id": last_id, "customers": rows}, ensure_ascii=False, indent=2) + "\n"
    try:
        drive.upload_file(folder_id, FILE_NAME, body, MIME, replace=True)
    except _errors() as e:
        return DriveResult(ok=False, message=f"드라이브 저장 대기: {e}")
    return DriveResult(ok=True, message="드라이브에 저장됨")
