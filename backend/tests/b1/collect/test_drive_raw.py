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
from app.b1_select.collect.base import CollectResult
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


FRI = date(2026, 11, 20)  # 보고 끝 금요일 → 표기 11/16~11/20
WEEK = "2026-11-16~11-20 주간 검역 보고"


def test_week_folder_matches_report_archive() -> None:
    """메일 탭 보고서 보관(config/b2/mail.json archive.folder_name)과 같은 주 폴더 이름."""
    from app.core.config import REPO_ROOT

    cfg = json.loads((REPO_ROOT / "backend/config/b2/mail.json").read_text(encoding="utf-8"))
    assert drive_raw.WEEK_FOLDER == cfg["archive"]["folder_name"]
    assert drive_raw.week_folder(FRI) == WEEK
    assert drive_raw.week_folder(date(2026, 11, 22)) == WEEK  # 옛 실행(일요일 끝)도 같은 주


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
    assert drive_raw.save(FRI, "impfood_unfit", [_item()]) == ""
    assert calls == []


def test_uploads_csv_into_week_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(drive_raw.FOLDER_ENV, "ROOT")
    calls = _fake_drive(monkeypatch)

    note = drive_raw.save(FRI, "impfood_unfit", [_item(1), _item(2)])

    assert note == "드라이브 저장 2건"
    # 보고서 보관과 같은 주 폴더(표기 월~금) → 수집 원문 (12-08)
    assert calls[0] == {"op": "folder", "parent": "ROOT", "name": WEEK}
    assert calls[1] == {"op": "folder", "parent": f"ROOT/{WEEK}", "name": "수집 원문"}
    up = calls[2]
    assert up["folder"] == f"ROOT/{WEEK}/수집 원문"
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
    assert drive_raw.save(FRI, "impfood_unfit", [_item()]).startswith("드라이브 저장 안 함")

    def broken(parent_id: str, name: str) -> str:
        raise drive.DriveError("올리기 실패(403)")

    monkeypatch.setattr(drive, "ensure_folder", broken)
    assert drive_raw.save(FRI, "impfood_unfit", [_item()]).startswith("드라이브 저장 실패")


def test_collect_puts_api_and_board_data_on_drive(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """드라이브엔 API + 게시판 화면 읽기 모두, Supabase엔 API만, 더미는 어디에도 (12-08)."""
    original = service.source_config()

    def cfg() -> list[dict[str, Any]]:
        out = []
        for s in original:
            if s["id"] in ("impfood_unfit", "mfds_notice"):
                s = {**s, "mode": "api", "api": {"map": {"key": "SEQ"}}}
            elif s["id"] == "impfood_law_policy":
                s = {**s, "mode": "auto", "enabled": True}
            elif s["id"] == "impfood_inspection":
                s = {**s, "mode": "demo", "enabled": True}
            out.append(s)
        return out

    def fake_get(url: str, params: dict[str, str] | None = None) -> Any:
        return SimpleNamespace(text=json.dumps(FOODSAFETY_OK, ensure_ascii=False))

    def board(run_id: int, start: date, end: date, s: dict[str, Any]) -> CollectResult:
        item = _item().model_copy(
            update={"id": "impfood_law_policy:1", "source": Source.impfood_law_policy}
        )
        return CollectResult(source="impfood_law_policy", status="ok", items=[item])

    server: list[int] = []
    monkeypatch.setattr(service, "source_config", cfg)
    monkeypatch.setitem(service.COLLECTORS, "impfood_law_policy", board)
    monkeypatch.setattr(service.server_db, "save", lambda items: server.append(len(items)) or "")
    monkeypatch.setattr(web, "get", fake_get)
    monkeypatch.setenv("IMPFOOD_UNFIT_API", "I9999")
    monkeypatch.setenv("FOODSAFETY_API_KEY", "virtual-key")
    monkeypatch.setenv(drive_raw.FOLDER_ENV, "ROOT")
    calls = _fake_drive(monkeypatch)
    h = auth_headers

    run = client.post("/api/core/runs", json={"reference_date": "2026-11-18"}, headers=h).json()
    res = client.post(
        f"/api/b1/runs/{run['id']}/collect",
        json={
            "sources": ["impfood_unfit", "mfds_notice", "impfood_inspection", "impfood_law_policy"]
        },
        headers=h,
    )
    by = {r["source"]: r for r in res.json()}

    assert "드라이브 저장 1건" in by["impfood_unfit"]["message"]
    assert "드라이브 저장 1건" in by["impfood_law_policy"]["message"]  # 게시판도 올림
    assert by["mfds_notice"]["status"] == "manual"  # API 설정 없음 → 올리지 않음
    assert "드라이브" not in by["impfood_inspection"]["message"]  # 더미 → 올리지 않음
    assert server == [1]  # Supabase는 API(impfood_unfit)만
    uploads = [c for c in calls if c["op"] == "upload"]
    assert sorted((c["folder"], c["name"]) for c in uploads) == [
        (f"ROOT/{WEEK}/수집 원문", "impfood_law_policy.csv"),
        (f"ROOT/{WEEK}/수집 원문", "impfood_unfit.csv"),
    ]
