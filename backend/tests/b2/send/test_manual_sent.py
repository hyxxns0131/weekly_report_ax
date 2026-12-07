"""B2-05 직접 보낸 메일 '보냄' 표시 (12/7, 주차 마감 체크리스트). 가상 고객사 A사·B사."""

from typing import Any

from fastapi.testclient import TestClient

H = dict[str, str]


def _post(client: TestClient, h: H, draft_id: int, action: str) -> Any:
    return client.post(f"/api/b2/drafts/{draft_id}/{action}", headers=h)


def test_mark_sent_needs_approval(
    client: TestClient, auth_headers: H, drafts: dict[str, Any]
) -> None:
    did = drafts["staff"]["id"]
    res = _post(client, auth_headers, did, "mark-sent")
    assert res.status_code == 409
    assert "먼저 [승인]" in res.json()["detail"]


def test_mark_sent_then_undo(client: TestClient, auth_headers: H, drafts: dict[str, Any]) -> None:
    h = auth_headers
    did = drafts["staff"]["id"]
    client.post(f"/api/b2/drafts/{did}/approve", json={"acknowledge_warnings": True}, headers=h)

    sent = _post(client, h, did, "mark-sent").json()
    assert sent["status"] == "sent" and sent["sent_at"]
    assert sent["gmail_message_id"] is None  # Gmail로 보낸 게 아니다

    close = client.get(f"/api/core/runs/{drafts['_run']['id']}/close", headers=h).json()
    staff = next(m for m in close["mails"] if m["kind"] == "staff_summary")
    assert staff["sent"] is True

    back = _post(client, h, did, "unmark-sent").json()
    assert back["status"] == "approved" and back["sent_at"] is None
