"""B1-02~06 수집 원문 구글 드라이브 보관 (collect/drive_raw.py).

실제 드라이브는 부르지 않는다 (core/storage/drive.py의 ensure_folder·upload_file을 가짜로 바꾼다).
자료는 모두 가상이다.
"""

import csv
import io
import json
from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b1_select.collect import drive_raw, service, web
from app.core.gmail_client import GoogleAuthError
from app.core.schema import RawItem, Source
from app.core.storage import drive
from app.core.storage.local_db import now_kst

FOODSAFETY_OK = {
    "I9999": {
        "total_count": "1",
        "RESULT": {"CODE": "INFO-000", "MSG": "정상처리되었습니다."},
        "row": [{"SEQ": "1", "PRDT_NM": "가상 냉동새우", "DSPS_DT": "20261118"}],
    }
}


def _item(n: int = 1) -> RawItem:
    return RawItem(
        id=f"impfood_unfit:{n}",
        run_id=1,
        source=Source.impfood_unfit,
        title="가상 냉동새우, 쉼표 포함",
        body="제품명: 가상 냉동새우\n위반내역: 이산화황 검출[기준: 불검출]",
        posted_at=date(2026, 11, 18),
        url=None,
        collected_at=now_kst(),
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


def test_off_without_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_drive(monkeypatch)
    assert drive_raw.save("2026년 11월 4주차", "impfood_unfit", [_item()]) == ""
    assert calls == []


def test_uploads_csv_into_week_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(drive_raw.FOLDER_ENV, "ROOT")
    calls = _fake_drive(monkeypatch)

    note = drive_raw.save("2026년 11월 4주차", "impfood_unfit", [_item(1), _item(2)])

    assert note == "드라이브 저장 2건"
    assert calls[0] == {"op": "folder", "parent": "ROOT", "name": "2026년 11월 4주차"}
    up = calls[1]
    assert up["folder"] == "ROOT/2026년 11월 4주차"
    assert up["name"] == "impfood_unfit.csv"
    assert up["mime"] == "text/csv" and up["replace"] is True
    raw = up["content"]
    assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    assert [r["id"] for r in rows] == ["impfood_unfit:1", "impfood_unfit:2"]
    assert rows[0]["title"] == "가상 냉동새우, 쉼표 포함"
    assert rows[0]["posted_at"] == "2026-11-18"
    assert "[기준: 불검출]" in rows[0]["body"]


def test_failures_do_not_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(drive_raw.FOLDER_ENV, "ROOT")

    def no_login(parent_id: str, name: str) -> str:
        raise GoogleAuthError("토큰 없음")

    monkeypatch.setattr(drive, "ensure_folder", no_login)
    assert drive_raw.save("주차", "impfood_unfit", [_item()]).startswith("드라이브 저장 안 함")

    def broken(parent_id: str, name: str) -> str:
        raise drive.DriveError("올리기 실패(403)")

    monkeypatch.setattr(drive, "ensure_folder", broken)
    assert drive_raw.save("주차", "impfood_unfit", [_item()]).startswith("드라이브 저장 실패")


def test_collect_puts_only_api_data_on_drive(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    original = service.source_config()

    def cfg() -> list[dict[str, Any]]:
        return [
            {**s, "mode": "api", "api": {"map": {"key": "SEQ"}}}
            if s["id"] in ("impfood_unfit", "mfds_notice")
            else s
            for s in original
        ]

    def fake_get(url: str, params: dict[str, str] | None = None) -> Any:
        return SimpleNamespace(text=json.dumps(FOODSAFETY_OK, ensure_ascii=False))

    monkeypatch.setattr(service, "source_config", cfg)
    monkeypatch.setattr(web, "get", fake_get)
    monkeypatch.setenv("IMPFOOD_UNFIT_API", "I9999")
    monkeypatch.setenv("FOODSAFETY_API_KEY", "virtual-key")
    monkeypatch.setenv(drive_raw.FOLDER_ENV, "ROOT")
    calls = _fake_drive(monkeypatch)
    h = auth_headers

    run = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()
    res = client.post(
        f"/api/b1/runs/{run['id']}/collect",
        json={"sources": ["impfood_unfit", "mfds_notice", "impfood_inspection"]},
        headers=h,
    )
    by = {r["source"]: r for r in res.json()}

    assert "드라이브 저장 1건" in by["impfood_unfit"]["message"]
    assert by["mfds_notice"]["status"] == "manual"  # API 설정 없음 → 올리지 않음
    assert "드라이브" not in by["impfood_inspection"]["message"]  # 더미 → 올리지 않음
    uploads = [c for c in calls if c["op"] == "upload"]
    assert [(c["folder"], c["name"]) for c in uploads] == [
        (f"ROOT/{run['week_label']}", "impfood_unfit.csv")
    ]
