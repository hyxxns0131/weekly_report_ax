"""B1-07 Gmail 수신. 가짜 Gmail 서비스로 시험한다 (실제 메일함을 읽지 않음)."""

import base64
from datetime import date
from typing import Any

import pytest

from app.b1_select.collect.sources import gmail_inbox
from app.core.gmail_client import GoogleAuthError

START, END = date(2026, 11, 16), date(2026, 11, 22)


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode().rstrip("=")


MSG = {
    "id": "m1",
    "internalDate": str(int(1763600000 * 1000)),  # 2025-11-20 KST 무렵 (값만 확인용)
    "snippet": "요약",
    "payload": {
        "headers": [
            {"name": "Subject", "value": "[가상] 수입식품 주간 소식"},
            {"name": "From", "value": "news@example.go.kr"},
        ],
        "mimeType": "multipart/alternative",
        "parts": [
            {"mimeType": "text/html", "body": {"data": _b64("<p>가상 <b>공지</b></p><br>둘째 줄")}},
        ],
    },
}


class _Req:
    def __init__(self, value: Any) -> None:
        self.value = value

    def execute(self) -> Any:
        return self.value


class _Messages:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def list(self, **kw: Any) -> _Req:
        self.queries.append(kw["q"])
        return _Req({"messages": [{"id": "m1"}]})

    def get(self, **kw: Any) -> _Req:
        return _Req(MSG)


class _Service:
    def __init__(self, msgs: _Messages) -> None:
        self.msgs = msgs

    def users(self) -> "_Service":
        return self

    def messages(self) -> _Messages:
        return self.msgs


def test_empty_query_reads_nothing() -> None:
    r = gmail_inbox.collect(1, START, END, {})
    assert r.status == "manual" and r.items == [] and "GMAIL_INBOX_QUERY" in r.message


def test_reads_matching_mail_in_period(monkeypatch: pytest.MonkeyPatch) -> None:
    msgs = _Messages()
    monkeypatch.setenv(gmail_inbox.QUERY_ENV, "from:news@example.go.kr")
    monkeypatch.setattr(gmail_inbox, "_service", lambda: _Service(msgs))
    r = gmail_inbox.collect(1, START, END, {})
    assert r.status == "ok" and len(r.items) == 1
    assert msgs.queries == ["(from:news@example.go.kr) after:2026/11/16 before:2026/11/23"]
    item = r.items[0]
    assert item.title == "[가상] 수입식품 주간 소식" and item.source.value == "gmail_inbox"
    assert item.body.startswith("보낸 사람: news@example.go.kr\n가상 공지")
    assert "둘째 줄" in item.body and item.url and item.url.endswith("m1")


def test_missing_permission_fails_softly(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_scope() -> Any:
        raise GoogleAuthError("권한 없음(gmail.readonly)")

    monkeypatch.setenv(gmail_inbox.QUERY_ENV, "from:news@example.go.kr")
    monkeypatch.setattr(gmail_inbox, "_service", no_scope)
    r = gmail_inbox.collect(1, START, END, {})
    assert r.status == "failed" and "Gmail 읽기 권한 필요" in r.message
