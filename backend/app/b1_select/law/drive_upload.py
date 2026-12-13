"""B1-12 법제처에서 받은 이번 주 법령을 구글 드라이브에도 남기기 (12-11 사용자 요청).

- 올릴 곳: 보고서 보관 폴더(.env의 DRIVE_REPORTS_FOLDER_ID) → 주 폴더 → "법령자료" →
  `법제처 법령.csv`. 주 폴더 이름은 수집 원문(collect/drive_raw.py)·보고서 보관과 같다.
- 올리는 것: 법령 확인(③)에서 이번 주 법령으로 고른 것(공포·고시일 기준, 지난 마감일 규칙 포함).
  법제처 응답 값(법령명·구분·제·개정·번호·공포·고시일·시행일·조항·출처)만 쓴다.
  AI 요지·담당자 요지·관련 고객사는 넣지 않는다 (공개 원문만, AGENTS.md 5-1).
- 같은 주에 다시 확인하면 그 파일을 새 내용으로 바꾼다. 데모 모드·폴더 ID 없음이면 올리지 않는다.
- 올리다 실패해도 법령 확인은 실패로 치지 않는다 (로컬 DB에는 저장됨).
"""

import csv
import io
from datetime import date

from app.b1_select.collect import drive_raw
from app.core.gmail_client import GoogleAuthError
from app.core.schema import LawChange
from app.core.storage import drive

LAW_FOLDER = "법령자료"
FILE_NAME = "법제처 법령.csv"
COLUMNS = [
    "법령명",
    "구분",
    "제·개정",
    "번호",
    "공포·고시일",
    "시행일",
    "주요 조항",
    "출처",
    "id",
]


def to_csv(laws: list[LawChange]) -> bytes:
    """엑셀·드라이브 미리보기에서 한글이 깨지지 않게 UTF-8 BOM을 붙인다."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=COLUMNS)
    writer.writeheader()
    for c in laws:
        writer.writerow(
            {
                "법령명": c.law_name or "",
                "구분": c.kind or "",
                "제·개정": c.change_type or "",
                "번호": c.number or "",
                "공포·고시일": c.promulgated_at.isoformat() if c.promulgated_at else "",
                "시행일": c.effective_at.isoformat() if c.effective_at else "",
                "주요 조항": c.articles or "",
                "출처": c.source_url or "",
                "id": c.id,
            }
        )
    return buf.getvalue().encode("utf-8-sig")


def save(period_end: date, laws: list[LawChange]) -> str:
    """드라이브에 올리고 화면에 보일 한 줄을 돌려준다. 꺼져 있거나 법령이 없으면 빈 문자열."""
    if not laws:
        return ""
    root = drive_raw.folder_id()
    if not root:
        return ""
    try:
        week = drive.ensure_folder(root, drive_raw.week_folder(period_end))
        folder = drive.ensure_folder(week, LAW_FOLDER)
        drive.upload_file(folder, FILE_NAME, to_csv(laws), mime_type="text/csv", replace=True)
    except GoogleAuthError as e:
        return f"법령 드라이브 저장 안 함(로그인 필요): {e}"
    except Exception as e:  # noqa: BLE001 - 드라이브 실패가 법령 확인을 멈추지 않게
        return f"법령 드라이브 저장 실패(로컬 DB에는 저장): {e}"
    return f"법령 드라이브 저장 {len(laws)}건 ({LAW_FOLDER})"
