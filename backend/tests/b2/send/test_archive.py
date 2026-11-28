"""B2-08 드라이브 보관 (가짜 드라이브, 가상 고객사 A사·B사).

진짜 드라이브·Gmail로는 나가지 않는다.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.storage.drive import DriveError
from tests.b2.send.conftest import FAKE_ROOT, FakeDrafts, FakeDrive, set_env

H = dict[str, str]


def _approve(client: TestClient, h: H, draft_id: int) -> Any:
    return client.post(
        f"/api/b2/drafts/{draft_id}/approve", json={"acknowledge_warnings": True}, headers=h
    )


def _archive(client: TestClient, h: H, draft_id: int) -> Any:
    return client.post(f"/api/b2/drafts/{draft_id}/archive", headers=h)


def _state(client: TestClient, h: H, drafts: dict[str, Any]) -> dict[str, Any]:
    res = client.get(f"/api/b2/runs/{drafts['_run']['id']}/archive", headers=h)
    assert res.status_code == 200, res.text
    data: dict[str, Any] = res.json()
    return data


def _draft(client: TestClient, h: H, drafts: dict[str, Any], did: int) -> dict[str, Any]:
    got = client.get(f"/api/b2/runs/{drafts['_run']['id']}/drafts", headers=h).json()
    found: dict[str, Any] = next(d for d in got if d["id"] == did)
    return found


def _customer_id(drafts: dict[str, Any]) -> str:
    return next(k for k in drafts if k not in ("staff", "_run"))


# ── 막는 경우 ─────────────────────────────────────────


def test_unapproved_draft_is_409(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    res = _archive(client, auth_headers, drafts["staff"]["id"])
    assert res.status_code == 409
    assert "승인" in res.json()["detail"]
    assert fake_drive.uploads == []


def test_empty_folder_id_stops_safely(
    client: TestClient,
    auth_headers: H,
    drafts: dict[str, Any],
    fake_drive: FakeDrive,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """폴더 ID가 비면 503 + 쉬운 안내, 아무것도 올리지 않고 실패 사유를 기록한다."""
    set_env(monkeypatch, "DRIVE_REPORTS_FOLDER_ID", "")
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    res = _archive(client, auth_headers, did)
    assert res.status_code == 503
    assert "DRIVE_REPORTS_FOLDER_ID" in res.json()["detail"]
    assert fake_drive.uploads == []
    st = _state(client, auth_headers, drafts)
    assert st["folder_set"] is False
    assert "DRIVE_REPORTS_FOLDER_ID" in st["drafts"][str(did)]["error"]


def test_no_google_permission_stops_safely(
    client: TestClient,
    auth_headers: H,
    drafts: dict[str, Any],
    fake_drive: FakeDrive,
) -> None:
    from app.core.gmail_client import GoogleAuthError

    fake_drive.fail = GoogleAuthError("구글 토큰에 필요한 권한이 없습니다(drive.file).")
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    res = _archive(client, auth_headers, did)
    assert res.status_code == 503
    assert "drive.file" in res.json()["detail"]
    assert fake_drive.uploads == []


def test_drive_error_is_502(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    fake_drive.fail = DriveError("드라이브 올리기 실패(403): 메일_담당자용.txt")
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    res = _archive(client, auth_headers, did)
    assert res.status_code == 502
    assert "403" in res.json()["detail"]


def test_connection_error_is_502_not_500(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    fake_drive.fail = TimeoutError("timed out")
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    res = _archive(client, auth_headers, did)
    assert res.status_code == 502
    assert "TimeoutError" in res.json()["detail"]


# ── 보관 성공 ─────────────────────────────────────────


def test_approved_staff_mail_and_report_archived(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    """발송 꺼짐(직접 보냄) 상태에서도 승인한 메일은 보관한다. 보고서도 함께 올라가고 확정된다."""
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    res = _archive(client, auth_headers, did)
    assert res.status_code == 200, res.text
    assert res.json()["link"].startswith("https://drive.example/")

    folder = next(iter(fake_drive.folders.values()))
    assert folder.startswith(FAKE_ROOT + "/")
    name = next(iter(fake_drive.folders))
    assert name.endswith("주간 검역 보고") and "~" in name
    assert [u[1] for u in fake_drive.uploads] == ["메일_담당자용.txt", "보고서.txt"]
    assert all(u[2] for u in fake_drive.uploads)  # 같은 이름이면 바꾸기

    mail = fake_drive.text("메일_담당자용.txt")
    assert mail.startswith("﻿제목: ")
    assert "승인함 · 프로그램 발송 전" in mail
    assert "받는 사람: 담당자 2명" in mail
    assert "@" not in mail.split("-" * 40)[0]  # 머리말에 주소를 쓰지 않는다
    assert "주간 수입식품 검역 보고서 (확정본)" in fake_drive.text("보고서.txt")

    st = _state(client, auth_headers, drafts)
    assert st["folder_set"] is True
    assert st["report_confirmed"] is True
    assert st["report"]["name"] == "보고서.txt"
    assert st["drafts"][str(did)]["error"] is None


def test_customer_file_uses_pseudonym_only(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    cid = _customer_id(drafts)
    did = drafts[cid]["id"]
    _approve(client, auth_headers, did)
    res = _archive(client, auth_headers, did)
    assert res.status_code == 200, res.text
    names = [u[1] for u in fake_drive.uploads]
    assert names == [f"메일_고객사_{cid}.txt"]  # 고객사 메일은 보고서를 함께 올리지 않는다
    assert "사" not in names[0].removeprefix("메일_고객사_")  # 가명 ID만 (A사 같은 이름 없음)
    assert _state(client, auth_headers, drafts)["report_confirmed"] is False


def test_archive_again_replaces_same_file(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    _archive(client, auth_headers, did)
    _archive(client, auth_headers, did)
    assert len(fake_drive.folders) == 1
    assert len(fake_drive.files) == 2  # 담당자 메일 1 + 보고서 1, 쌓이지 않는다


def test_failure_then_success_clears_error(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    fake_drive.fail = DriveError("드라이브 올리기 실패(500)")
    assert _archive(client, auth_headers, did).status_code == 502
    fake_drive.fail = None
    assert _archive(client, auth_headers, did).status_code == 200
    rec = _state(client, auth_headers, drafts)["drafts"][str(did)]
    assert rec["error"] is None and rec["name"] == "메일_담당자용.txt"


def test_rebuild_report_keeps_record_but_unconfirms(
    client: TestClient, auth_headers: H, drafts: dict[str, Any]
) -> None:
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    _archive(client, auth_headers, did)
    client.post(f"/api/b2/runs/{drafts['_run']['id']}/report", headers=auth_headers)
    st = _state(client, auth_headers, drafts)
    assert st["report_confirmed"] is False
    assert st["drafts"][str(did)]["name"] == "메일_담당자용.txt"


# ── 발송 뒤 자동 보관 ───────────────────────────────────


def test_send_archives_automatically(
    client: TestClient,
    auth_headers: H,
    drafts: dict[str, Any],
    fake_drive: FakeDrive,
    fake_gmail: FakeDrafts,
) -> None:
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    res = client.post(f"/api/b2/drafts/{did}/send", headers=auth_headers)
    assert res.status_code == 200, res.text
    assert "발송함 (이 프로그램에서 Gmail로 보냄)" in fake_drive.text("메일_담당자용.txt")
    assert "Gmail 메일 ID: m-" in fake_drive.text("메일_담당자용.txt")


def test_archive_failure_after_send_keeps_sent(
    client: TestClient,
    auth_headers: H,
    drafts: dict[str, Any],
    fake_drive: FakeDrive,
    fake_gmail: FakeDrafts,
) -> None:
    """보관이 실패해도 '발송함' 기록은 그대로, 실패 사유만 남는다. 다시 보관할 수 있다."""
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    fake_drive.fail = DriveError("드라이브 올리기 실패(503)")
    res = client.post(f"/api/b2/drafts/{did}/send", headers=auth_headers)
    assert res.status_code == 200, res.text
    d = _draft(client, auth_headers, drafts, did)
    assert d["status"] == "sent" and d["gmail_message_id"]
    assert "503" in _state(client, auth_headers, drafts)["drafts"][str(did)]["error"]

    fake_drive.fail = None
    assert _archive(client, auth_headers, did).status_code == 200
    assert _draft(client, auth_headers, drafts, did)["status"] == "sent"


def test_send_switch_off_does_not_archive(
    client: TestClient,
    auth_headers: H,
    drafts: dict[str, Any],
    fake_drive: FakeDrive,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """발송 꺼짐(403)이면 보내지도 보관하지도 않는다. 보관은 [드라이브에 보관]으로 따로."""
    set_env(monkeypatch, "MAIL_SEND_ENABLED", "false")
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    assert client.post(f"/api/b2/drafts/{did}/send", headers=auth_headers).status_code == 403
    assert fake_drive.uploads == []
