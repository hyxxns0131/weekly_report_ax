"""B2-08 담당자용 요약 메일 드라이브 저장 (가짜 드라이브, 가상 고객사 A사·B사).

12/10 SAMC 7번 답: 주차 마감 때 그 주 담당자용 요약 메일 1통만 주 폴더에 저장한다.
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


def _run_id(drafts: dict[str, Any]) -> int:
    rid: int = drafts["_run"]["id"]
    return rid


def _archive(client: TestClient, h: H, drafts: dict[str, Any]) -> Any:
    return client.post(f"/api/b2/runs/{_run_id(drafts)}/archive", headers=h)


def _state(client: TestClient, h: H, drafts: dict[str, Any]) -> dict[str, Any]:
    res = client.get(f"/api/b2/runs/{_run_id(drafts)}/archive", headers=h)
    assert res.status_code == 200, res.text
    data: dict[str, Any] = res.json()
    return data


def _week_label(drafts: dict[str, Any]) -> str:
    from app.core.storage import local_db

    run = local_db.get_run(_run_id(drafts))
    assert run is not None
    return run.week_label


# ── 막는 경우 ─────────────────────────────────────────


def test_unapproved_staff_mail_is_409_and_recorded(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    """승인 전이면 올리지 않고, 마감 칸에 보이도록 실패 사유를 남긴다."""
    res = _archive(client, auth_headers, drafts)
    assert res.status_code == 409
    assert "승인" in res.json()["detail"]
    assert fake_drive.uploads == []
    assert "승인" in _state(client, auth_headers, drafts)["staff"]["error"]


def test_no_staff_draft_is_409(client: TestClient, auth_headers: H) -> None:
    run_id = client.post(
        "/api/core/runs", json={"reference_date": "2026-11-11"}, headers=auth_headers
    ).json()["id"]
    res = client.post(f"/api/b2/runs/{run_id}/archive", headers=auth_headers)
    assert res.status_code == 409
    assert "메일 초안 만들기" in res.json()["detail"]


def test_empty_folder_id_stops_safely(
    client: TestClient,
    auth_headers: H,
    drafts: dict[str, Any],
    fake_drive: FakeDrive,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """폴더 ID가 비면 503 + 쉬운 안내, 아무것도 올리지 않고 실패 사유를 기록한다."""
    set_env(monkeypatch, "DRIVE_REPORTS_FOLDER_ID", "")
    _approve(client, auth_headers, drafts["staff"]["id"])
    res = _archive(client, auth_headers, drafts)
    assert res.status_code == 503
    assert "DRIVE_REPORTS_FOLDER_ID" in res.json()["detail"]
    assert fake_drive.uploads == []
    st = _state(client, auth_headers, drafts)
    assert st["folder_set"] is False
    assert "DRIVE_REPORTS_FOLDER_ID" in st["staff"]["error"]


def test_no_google_permission_stops_safely(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    from app.core.gmail_client import GoogleAuthError

    fake_drive.fail = GoogleAuthError("구글 토큰에 필요한 권한이 없습니다(drive.file).")
    _approve(client, auth_headers, drafts["staff"]["id"])
    res = _archive(client, auth_headers, drafts)
    assert res.status_code == 503
    assert "drive.file" in res.json()["detail"]
    assert fake_drive.uploads == []


def test_drive_error_is_502(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    fake_drive.fail = DriveError("드라이브 올리기 실패(403)")
    _approve(client, auth_headers, drafts["staff"]["id"])
    res = _archive(client, auth_headers, drafts)
    assert res.status_code == 502
    assert "403" in res.json()["detail"]


def test_connection_error_is_502_not_500(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    fake_drive.fail = TimeoutError("timed out")
    _approve(client, auth_headers, drafts["staff"]["id"])
    res = _archive(client, auth_headers, drafts)
    assert res.status_code == 502
    assert "TimeoutError" in res.json()["detail"]


# ── 저장 성공 ─────────────────────────────────────────


def test_only_staff_summary_saved_in_week_folder(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    """담당자용 요약 1통만 주 폴더에. 고객사 메일·보고서 파일은 올리지 않는다."""
    for key, d in drafts.items():
        if key != "_run":
            _approve(client, auth_headers, d["id"])
    res = _archive(client, auth_headers, drafts)
    assert res.status_code == 200, res.text
    assert res.json()["link"].startswith("https://drive.example/")

    name = next(iter(fake_drive.folders))
    assert fake_drive.folders[name].startswith(FAKE_ROOT + "/")
    assert name.endswith("주간 검역 보고") and "~" in name
    week = _week_label(drafts)
    assert [u[1] for u in fake_drive.uploads] == [f"{week} 담당자용 요약 메일"]
    assert all(u[2] for u in fake_drive.uploads)  # 같은 이름이면 바꾸기

    text = fake_drive.text(f"{week} 담당자용 요약 메일")
    assert fake_drive.docs[f"{week} 담당자용 요약 메일"] is True  # 구글 문서로 바꿔 저장
    assert "고치지" in (fake_drive.locks[f"{week} 담당자용 요약 메일"] or "")  # 잠금(읽기 전용)
    assert text.startswith("<!DOCTYPE html>")
    head, body = text.split("<hr>", 1)
    assert f">{week}<" in head and ">승인함<" in head and ">마감 전<" in head
    assert "@" not in head  # 머리에 메일 주소를 쓰지 않는다
    assert "<table" in body and "| 중국 |" not in body  # 표는 진짜 표로 (기호 아님)
    assert "**" not in body

    st = _state(client, auth_headers, drafts)
    assert st["folder_set"] is True
    assert st["file_name"] == f"{week} 담당자용 요약 메일"
    assert st["staff"]["error"] is None


def test_closed_and_sent_shown_in_file(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    from app.core.storage import local_db

    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    client.post(f"/api/b2/drafts/{did}/mark-sent", headers=auth_headers)
    local_db.close_run(_run_id(drafts), "admin")
    assert _archive(client, auth_headers, drafts).status_code == 200
    text = fake_drive.text(f"{_week_label(drafts)} 담당자용 요약 메일")
    assert ">보냄 (주차 마감 체크)<" in text and ">admin · " in text


def test_save_again_replaces_same_file(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    _approve(client, auth_headers, drafts["staff"]["id"])
    _archive(client, auth_headers, drafts)
    _archive(client, auth_headers, drafts)
    assert len(fake_drive.folders) == 1
    assert len(fake_drive.files) == 1  # 쌓이지 않는다


def test_failure_then_success_clears_error(
    client: TestClient, auth_headers: H, drafts: dict[str, Any], fake_drive: FakeDrive
) -> None:
    _approve(client, auth_headers, drafts["staff"]["id"])
    fake_drive.fail = DriveError("드라이브 올리기 실패(500)")
    assert _archive(client, auth_headers, drafts).status_code == 502
    fake_drive.fail = None
    assert _archive(client, auth_headers, drafts).status_code == 200
    rec = _state(client, auth_headers, drafts)["staff"]
    assert rec["error"] is None and rec["name"].endswith("담당자용 요약 메일")


def test_rebuild_report_keeps_record(
    client: TestClient, auth_headers: H, drafts: dict[str, Any]
) -> None:
    _approve(client, auth_headers, drafts["staff"]["id"])
    _archive(client, auth_headers, drafts)
    client.post(f"/api/b2/runs/{_run_id(drafts)}/report", headers=auth_headers)
    assert _state(client, auth_headers, drafts)["staff"]["name"]


def test_old_per_draft_endpoint_is_gone(
    client: TestClient, auth_headers: H, drafts: dict[str, Any]
) -> None:
    res = client.post(f"/api/b2/drafts/{drafts['staff']['id']}/archive", headers=auth_headers)
    assert res.status_code in (404, 405)


def test_send_does_not_archive(
    client: TestClient,
    auth_headers: H,
    drafts: dict[str, Any],
    fake_drive: FakeDrive,
    fake_gmail: FakeDrafts,
) -> None:
    """드라이브 저장은 주차 마감 때만. 메일을 보내도 자동으로 올리지 않는다."""
    did = drafts["staff"]["id"]
    _approve(client, auth_headers, did)
    res = client.post(f"/api/b2/drafts/{did}/send", headers=auth_headers)
    assert res.status_code == 200, res.text
    assert fake_drive.uploads == []


# ── 프로그램 안 이력 ───────────────────────────────────


def test_history_lists_staff_mail_per_week(
    client: TestClient, auth_headers: H, drafts: dict[str, Any]
) -> None:
    _approve(client, auth_headers, drafts["staff"]["id"])
    _archive(client, auth_headers, drafts)
    res = client.get("/api/b2/archive/history", headers=auth_headers)
    assert res.status_code == 200, res.text
    row = next(r for r in res.json() if r["run_id"] == _run_id(drafts))
    assert row["draft_id"] == drafts["staff"]["id"]
    assert row["status"] == "approved" and row["subject"]
    assert row["week_label"] == _week_label(drafts)
    assert row["archive"]["link"].startswith("https://drive.example/")
    assert row["closed_at"] is None
