"""수집한 공개 원문을 구글 드라이브에도 남기기 (B1-02~06, LSH).

- 자동 수집한 공개 원문을 모두 올린다: 공식 API + 게시판 화면 읽기 (12-08, 예전엔 API만).
  더미(저장해 둔 가상 응답)·수동 업로드는 올리지 않는다. Supabase(server_db)는 지금처럼 API만.
- 올릴 곳 (12-08): 보고서 보관 폴더(.env의 DRIVE_REPORTS_FOLDER_ID) → 주 폴더 →
  "수집 원문" → 출처별 CSV 1개(`impfood_unfit.csv` 등).
  주 폴더 이름은 메일 탭 보고서 보관(b2_mail/send/archive.py, config/b2/mail.json의
  archive.folder_name)과 같게 지어 보고서·메일과 한 폴더에 모인다. b1은 b2 코드를 부르지 않으므로
  이름 규칙을 WEEK_FOLDER에 똑같이 둔다 (KHW가 바꾸면 같이 바꾼다, 테스트가 둘을 비교한다).
  같은 주에 다시 수집하면 그 파일을 새 내용으로 바꾼다. 폴더 ID가 비어 있으면 아무것도 하지 않는다.
- 올리기는 core/storage/drive.py의 ensure_folder·upload_file(drive.file 권한)을 쓴다.
  권한은 core/gmail_client.py 로그인 한 번으로 받는다(SCOPES에 drive.file 포함).
- 공개 원문만 보낸다. 고객사명·매칭 결과·메일 본문은 보내지 않는다 (AGENTS.md 5-1).
- 올리다 실패해도 수집은 실패로 치지 않는다. 로컬 DB에는 이미 저장돼 다음 단계가 이어진다.
"""

import csv
import io
import os
from datetime import date

from app.core.config import get_settings
from app.core.gmail_client import GoogleAuthError
from app.core.period import shown_period
from app.core.schema import RawItem
from app.core.storage import drive

FOLDER_ENV = "DRIVE_REPORTS_FOLDER_ID"
WEEK_FOLDER = "{start}~{end} 주간 검역 보고"  # config/b2/mail.json archive.folder_name과 같게
RAW_FOLDER = "수집 원문"
COLUMNS = ["id", "source", "title", "posted_at", "url", "collected_at", "body"]


def folder_id() -> str:
    """보고서 보관 폴더 ID. 비어 있으면 드라이브에 올리지 않는다."""
    get_settings()  # .env를 읽어 os.environ에 올린다 (core/config.py)
    return os.environ.get(FOLDER_ENV, "").split("#")[0].strip()


def week_folder(period_end: date) -> str:
    """'2026-12-07~12-11 주간 검역 보고': 표기 기간 월~금 (보고서 보관과 같은 이름)."""
    start, end = (d.isoformat() for d in shown_period(period_end))
    return WEEK_FOLDER.format(start=start, end=end[5:])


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


def save(period_end: date, source: str, items: list[RawItem]) -> str:
    """드라이브에 올리고 화면에 보일 한 줄을 돌려준다. 꺼져 있으면 빈 문자열."""
    if not items:
        return ""
    root = folder_id()
    if not root:
        return ""
    try:
        week = drive.ensure_folder(root, week_folder(period_end))
        raw = drive.ensure_folder(week, RAW_FOLDER)
        drive.upload_file(raw, file_name(source), to_csv(items), mime_type="text/csv", replace=True)
    except GoogleAuthError as e:
        return f"드라이브 저장 안 함(로그인 필요): {e}"
    except Exception as e:  # noqa: BLE001 - 드라이브 실패가 수집을 멈추지 않게
        return f"드라이브 저장 실패(로컬 DB에는 저장): {e}"
    return f"드라이브 저장 {len(items)}건"
