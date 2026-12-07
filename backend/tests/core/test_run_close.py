"""주차는 날짜로 열고, 마감은 "메일을 다 예약했다"는 기록 (C-06, 12/7). 가상 고객사 ID만."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.storage import local_db

URL = "/api/core/runs"


def _today(monkeypatch: pytest.MonkeyPatch, iso: str) -> None:
    """기준일 없이 부를 때 쓰는 '오늘'을 정한다."""
    day = datetime.fromisoformat(iso).replace(hour=10, tzinfo=ZoneInfo("Asia/Seoul"))
    monkeypatch.setattr(local_db, "now_kst", lambda: day)


def _mail(run_id: int, kind: str, cid: str | None, status: str, warnings: str = "[]") -> None:
    with local_db.connect() as conn:
        conn.execute(
            "INSERT INTO mail_draft (run_id, kind, customer_id, subject, ai_body, warnings,"
            " status, updated_at) VALUES (?, ?, ?, '제목', '본문', ?, ?, '2026-12-07')",
            (run_id, kind, cid, warnings, status),
        )


def test_without_date_opens_this_week_by_date(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """월~금은 그 주, 토·일은 막 끝난 주. 같은 주는 몇 번 불러도 하나다."""
    h = auth_headers
    _today(monkeypatch, "2026-12-09")
    run = client.post(URL, json={}, headers=h).json()
    assert (run["period_start"], run["period_end"]) == ("2026-12-05", "2026-12-11")  # 수집 토~금
    assert (run["shown_start"], run["shown_end"]) == ("2026-12-07", "2026-12-11")  # 표기 월~금
    assert run["week_label"] == "2026년 12월 2주차"
    _today(monkeypatch, "2026-12-13")  # 일요일: 막 끝난 주
    assert client.post(URL, json={}, headers=h).json()["id"] == run["id"]
    assert len(client.get(URL, headers=h).json()) == 1


def test_this_week_opens_even_if_last_week_is_not_closed(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    h = auth_headers
    last = client.post(URL, json={"reference_date": "2026-12-04"}, headers=h).json()
    _today(monkeypatch, "2026-12-07")  # 월요일
    this = client.post(URL, json={}, headers=h).json()
    assert this["id"] != last["id"] and this["week_label"] == "2026년 12월 2주차"
    runs = client.get(URL, headers=h).json()
    assert [r["id"] for r in runs] == [this["id"], last["id"]]  # 최신 주차가 먼저
    assert runs[1]["closed_at"] is None  # 지난주는 "마감 전"으로 남는다


def test_old_mon_to_sun_run_is_the_same_week(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """12/7 이전에 월~일로 만든 실행이 있으면 같은 주(끝날의 금요일)로 보고 새로 만들지 않는다."""
    with local_db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO weekly_run (reference_date, period_start, period_end, week_label,"
            " created_by, created_at) VALUES ('2026-12-07', '2026-12-07', '2026-12-13',"
            " '옛 이름', 'test_admin', '2026-12-07T09:00:00+09:00')"
        )
        old_id = cur.lastrowid
    _today(monkeypatch, "2026-12-11")
    run = client.post(URL, json={}, headers=auth_headers).json()
    assert run["id"] == old_id
    assert run["week_label"] == "2026년 12월 2주차"  # 이름은 지금 규칙으로 다시 계산
    assert (run["shown_start"], run["shown_end"]) == ("2026-12-07", "2026-12-11")


def test_close_needs_every_mail_sent_and_only_records(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """체크리스트는 보낼 메일 하나씩. 모두 '보냄'이어야 마감되고, 마감은 기록만 남긴다."""
    h = auth_headers
    run = client.post(URL, json={"reference_date": "2026-12-11"}, headers=h).json()
    rid = run["id"]

    check = client.get(f"{URL}/{rid}/close", headers=h).json()
    assert check["mails"] == [] and check["ready"] is False
    assert check["note"] == "담당자용 메일 초안이 아직 없어요"

    _mail(rid, "staff_summary", None, "sent")
    _mail(rid, "customer", "C001", "approved")
    _mail(rid, "customer", "C002", "draft", '["[대상 제외] 보내지 마세요"]')  # 빠진 고객사
    check = client.get(f"{URL}/{rid}/close", headers=h).json()
    assert [(m["kind"], m["customer_id"], m["sent"]) for m in check["mails"]] == [
        ("staff_summary", None, True),
        ("customer", "C001", False),  # 빠진 고객사는 목록에 없다
    ]
    assert check["note"] == "아직 안 보낸 메일 1통"
    assert client.post(f"{URL}/{rid}/close", headers=h).status_code == 409

    with local_db.connect() as conn:
        conn.execute("UPDATE mail_draft SET status = 'sent' WHERE customer_id = 'C001'")
    assert client.get(f"{URL}/{rid}/close", headers=h).json()["ready"] is True

    closed = client.post(f"{URL}/{rid}/close", headers=h).json()
    assert closed["id"] == rid  # 다음 주를 열지 않는다
    assert closed["closed_by"] == "test_admin" and closed["closed_at"]
    assert len(client.get(URL, headers=h).json()) == 1

    # 다음 주는 마감과 상관없이 날짜로 열린다
    _today(monkeypatch, "2026-12-14")
    nxt = client.post(URL, json={}, headers=h).json()
    assert (nxt["period_start"], nxt["period_end"]) == ("2026-12-12", "2026-12-18")
    assert nxt["week_label"] == "2026년 12월 3주차"


def test_reopen_and_close_again_keeps_one_week(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    h = auth_headers
    rid = client.post(URL, json={"reference_date": "2026-12-11"}, headers=h).json()["id"]
    _mail(rid, "staff_summary", None, "sent")
    client.post(f"{URL}/{rid}/close", headers=h)

    reopened = client.post(f"{URL}/{rid}/reopen", headers=h).json()
    assert reopened["closed_at"] is None
    again = client.post(f"{URL}/{rid}/close", headers=h).json()
    assert again["id"] == rid and again["closed_at"]
    assert len(client.get(URL, headers=h).json()) == 1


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
    assert client.post(f"{URL}/1/close").status_code == 401
