"""B1-12 법제처 법령 구글 드라이브 보관 (law/drive_upload.py).

실제 드라이브는 부르지 않는다 (core/storage/drive.py의 ensure_folder·upload_file을 가짜로 바꾼다).
법령 이름 외 번호·날짜·내용은 모두 가상이다.
"""

import csv
import io
from datetime import date
from typing import Any

import pytest

from app.b1_select.collect import drive_raw
from app.b1_select.law import drive_upload
from app.core.gmail_client import GoogleAuthError
from app.core.schema import LawChange
from app.core.storage import drive

FRI = date(2026, 12, 11)
WEEK = "2026-12-07~12-11 주간 검역 보고"


def _law(n: int = 1) -> LawChange:
    return LawChange(
        id=f"law:{n}",
        law_name="가상 고시, 쉼표 포함",
        kind="행정규칙",
        change_type="일부개정",
        number="제2026-000호(가상)",
        promulgated_at=date(2026, 12, 8),
        effective_at=date(2027, 1, 1),
        articles="제1조 가상 조항",
        ai_summary="AI 요지는 올리지 않는다",
        final_summary="담당자 요지도 올리지 않는다",
        source_url="https://example.com/law",
    )


def _fake_drive(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def ensure_folder(parent_id: str, name: str) -> str:
        calls.append({"op": "folder", "parent": parent_id, "name": name})
        return f"{parent_id}/{name}"

    def upload_file(
        folder_id: str, name: str, content: bytes | str, mime_type: str = "", replace: bool = False
    ) -> None:
        calls.append(
            {
                "op": "upload",
                "folder": folder_id,
                "name": name,
                "content": content,
                "mime": mime_type,
                "replace": replace,
            }
        )

    monkeypatch.setattr(drive, "ensure_folder", ensure_folder)
    monkeypatch.setattr(drive, "upload_file", upload_file)
    return calls


def test_off_without_folder_or_laws(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_drive(monkeypatch)
    monkeypatch.setenv(drive_raw.FOLDER_ENV, "")
    assert drive_upload.save(FRI, [_law()]) == ""
    monkeypatch.setenv(drive_raw.FOLDER_ENV, "ROOT")
    assert drive_upload.save(FRI, []) == ""
    assert calls == []


def test_uploads_csv_into_week_law_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(drive_raw.FOLDER_ENV, "ROOT")
    calls = _fake_drive(monkeypatch)

    note = drive_upload.save(FRI, [_law(1), _law(2)])

    assert note == "법령 드라이브 저장 2건 (법령자료)"
    assert calls[0] == {"op": "folder", "parent": "ROOT", "name": WEEK}
    assert calls[1] == {"op": "folder", "parent": f"ROOT/{WEEK}", "name": "법령자료"}
    up = calls[2]
    assert up["folder"] == f"ROOT/{WEEK}/법령자료"
    assert up["name"] == "법제처 법령.csv"
    assert up["mime"] == "text/csv" and up["replace"] is True
    raw = up["content"]
    assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM
    text = raw.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert [r["id"] for r in rows] == ["law:1", "law:2"]
    assert rows[0]["법령명"] == "가상 고시, 쉼표 포함"
    assert rows[0]["공포·고시일"] == "2026-12-08" and rows[0]["시행일"] == "2027-01-01"
    assert rows[0]["주요 조항"] == "제1조 가상 조항"
    assert "요지" not in text  # AI·담당자 요지는 올리지 않는다


def test_failures_do_not_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(drive_raw.FOLDER_ENV, "ROOT")

    def no_login(parent_id: str, name: str) -> str:
        raise GoogleAuthError("토큰 없음")

    monkeypatch.setattr(drive, "ensure_folder", no_login)
    assert drive_upload.save(FRI, [_law()]).startswith("법령 드라이브 저장 안 함")

    def broken(parent_id: str, name: str) -> str:
        raise drive.DriveError("올리기 실패(403)")

    monkeypatch.setattr(drive, "ensure_folder", broken)
    assert drive_upload.save(FRI, [_law()]).startswith("법령 드라이브 저장 실패")
