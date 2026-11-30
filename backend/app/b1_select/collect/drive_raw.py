"""수집한 공개 원문을 구글 드라이브에도 남기기 (B1-02~06, LSH).

- 서버 DB(server_db, Supabase)와 같은 자료만 올린다: 공식 API에서 가져온 공개 원문.
  더미(저장해 둔 가상 응답)·수동 업로드는 올리지 않는다.
- 올릴 곳: .env의 DRIVE_RAW_FOLDER_ID 폴더 → 주차 폴더("2026년 11월 4주차") → 출처별 CSV 1개
  (`impfood_unfit.csv` 등). 같은 주에 다시 수집하면 그 파일을 새 내용으로 바꾼다.
  DRIVE_RAW_FOLDER_ID가 비어 있으면 아무것도 하지 않는다(기능 꺼짐).
- 올리기는 core/storage/drive.py의 ensure_folder·upload_file(drive.file 권한)을 쓴다.
  권한은 core/gmail_client.py 로그인 한 번으로 받는다(SCOPES에 drive.file 포함).
- 공개 원문만 보낸다. 고객사명·매칭 결과·메일 본문은 보내지 않는다 (AGENTS.md 5-1).
- 올리다 실패해도 수집은 실패로 치지 않는다. 로컬 DB에는 이미 저장돼 다음 단계가 이어진다.
"""

import csv
import io
import os

from app.core.config import get_settings
from app.core.gmail_client import GoogleAuthError
from app.core.schema import RawItem
from app.core.storage import drive

FOLDER_ENV = "DRIVE_RAW_FOLDER_ID"
COLUMNS = ["id", "source", "title", "posted_at", "url", "collected_at", "body"]


def folder_id() -> str:
    """원문 보관 폴더 ID. 비어 있으면 드라이브에 올리지 않는다."""
    get_settings()  # .env를 읽어 os.environ에 올린다 (core/config.py)
    return os.environ.get(FOLDER_ENV, "").split("#")[0].strip()


def file_name(source: str) -> str:
    return f"{source}.csv"


def to_csv(items: list[RawItem]) -> bytes:
    """엑셀·드라이브 미리보기에서 한글이 깨지지 않게 UTF-8 BOM을 붙인다."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=COLUMNS)
    writer.writeheader()
    for i in items:
        writer.writerow(
            {
                "id": i.id,
                "source": i.source.value,
                "title": i.title,
                "posted_at": i.posted_at.isoformat() if i.posted_at else "",
                "url": i.url or "",
                "collected_at": i.collected_at.isoformat(),
                "body": i.body,
            }
        )
    return buf.getvalue().encode("utf-8-sig")


def save(week_label: str, source: str, items: list[RawItem]) -> str:
    """드라이브에 올리고 화면에 보일 한 줄을 돌려준다. 꺼져 있으면 빈 문자열."""
    if not items:
        return ""
    root = folder_id()
    if not root:
        return ""
    try:
        week_folder = drive.ensure_folder(root, week_label)
        drive.upload_file(
            week_folder, file_name(source), to_csv(items), mime_type="text/csv", replace=True
        )
    except GoogleAuthError as e:
        return f"드라이브 저장 안 함(로그인 필요): {e}"
    except Exception as e:  # noqa: BLE001 - 드라이브 실패가 수집을 멈추지 않게
        return f"드라이브 저장 실패(로컬 DB에는 저장): {e}"
    return f"드라이브 저장 {len(items)}건"
