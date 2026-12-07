"""주차 마감 → 다음 주 열기, 주차 목록 (C-06, 12/7 KHW). 가상 고객사 ID만 쓴다."""

from fastapi.testclient import TestClient

from app.core.storage import local_db

URL = "/api/core/runs"


def _mail(run_id: int, kind: str, cid: str | None, status: str, warnings: str = "[]") -> None:
    with local_db.connect() as conn:
        conn.execute(
            "INSERT INTO mail_draft (run_id, kind, customer_id, subject, ai_body, warnings,"
            " status, updated_at) VALUES (?, ?, ?, '제목', '본문', ?, ?, '2026-12-07')",
            (run_id, kind, cid, warnings, status),
        )


def test_without_date_keeps_open_week(client: TestClient, auth_headers: dict[str, str]) -> None:
    """마감 전이면 날짜가 지나도 같은 주를 돌려준다 (수집 화면이 눌러도 새 주가 생기지 않음)."""
    first = client.post(URL, json={"reference_date": "2026-12-07"}, headers=auth_headers).json()
    assert first["period_start"] == "2026-11-30" and first["closed_at"] is None
    again = client.post(URL, json={}, headers=auth_headers).json()
    assert again["id"] == first["id"]
    assert len(client.get(URL, headers=auth_headers).json()) == 1


def test_close_needs_checklist_then_opens_next_week(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    h = auth_headers
    run = client.post(URL, json={"reference_date": "2026-12-07"}, headers=h).json()
    rid = run["id"]

    check = client.get(f"{URL}/{rid}/close", headers=h).json()
    assert [i["key"] for i in check["items"]] == ["staff", "customers", "sent"]
    assert check["ready"] is False  # 담당자용 메일이 없다

    _mail(rid, "staff_summary", None, "approved")
    _mail(rid, "customer", "C001", "draft")
    _mail(rid, "customer", "C002", "draft", '["[대상 제외] 보내지 마세요"]')  # 빠진 고객사
    check = client.get(f"{URL}/{rid}/close", headers=h).json()
    items = {i["key"]: i for i in check["items"]}
    assert items["staff"]["ok"] and not items["customers"]["ok"]
    assert items["customers"]["note"] == "승인 전 고객사 메일 1통"  # 빠진 고객사는 세지 않는다
    res = client.post(f"{URL}/{rid}/close", json={"sent_confirmed": True}, headers=h)
    assert res.status_code == 409

    with local_db.connect() as conn:
        conn.execute("UPDATE mail_draft SET status = 'approved' WHERE customer_id = 'C001'")
    assert client.get(f"{URL}/{rid}/close", headers=h).json()["ready"] is True
    res = client.post(f"{URL}/{rid}/close", json={}, headers=h)
    assert res.status_code == 409  # "보냈어요" 체크 없이는 마감 안 됨

    nxt = client.post(f"{URL}/{rid}/close", json={"sent_confirmed": True}, headers=h).json()
    assert (nxt["period_start"], nxt["period_end"]) == ("2026-12-07", "2026-12-13")
    assert nxt["week_label"] == "2026년 12월 2주차"
    closed = client.get(f"{URL}/{rid}/status", headers=h).json()["run"]
    assert closed["closed_by"] == "test_admin" and closed["closed_at"]

    # 마감 뒤에는 기준일 없이 부르면 다음 주, 목록은 최신 주차가 먼저
    assert client.post(URL, json={}, headers=h).json()["id"] == nxt["id"]
    assert client.get(f"{URL}/latest", headers=h).json()["id"] == nxt["id"]
    weeks = [r["period_start"] for r in client.get(URL, headers=h).json()]
    assert weeks == ["2026-12-07", "2026-11-30"]


def test_reopen_and_close_again_does_not_duplicate_next_week(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    h = auth_headers
    rid = client.post(URL, json={"reference_date": "2026-12-07"}, headers=h).json()["id"]
    _mail(rid, "staff_summary", None, "approved")
    nxt = client.post(f"{URL}/{rid}/close", json={"sent_confirmed": True}, headers=h).json()

    reopened = client.post(f"{URL}/{rid}/reopen", headers=h).json()
    assert reopened["closed_at"] is None
    again = client.post(f"{URL}/{rid}/close", json={"sent_confirmed": True}, headers=h).json()
    assert again["id"] == nxt["id"]
    assert len(client.get(URL, headers=h).json()) == 2


def test_list_keeps_latest_run_per_week(client: TestClient, auth_headers: dict[str, str]) -> None:
    """같은 주에 실행이 여러 개인 옛 자료(#75 이전)는 가장 최근 것 하나만 목록에 보인다."""
    h = auth_headers
    client.post(URL, json={"reference_date": "2026-11-27"}, headers=h)
    newer = client.post(URL, json={"reference_date": "2026-11-29"}, headers=h).json()
    older_week = client.post(URL, json={"reference_date": "2026-11-20"}, headers=h).json()
    runs = client.get(URL, headers=h).json()
    assert [r["id"] for r in runs] == [newer["id"], older_week["id"]]


def test_close_needs_login(client: TestClient) -> None:
    assert client.get(URL).status_code == 401
    assert client.post(f"{URL}/1/close", json={"sent_confirmed": True}).status_code == 401
