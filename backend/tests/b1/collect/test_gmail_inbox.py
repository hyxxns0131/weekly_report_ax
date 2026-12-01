"""B1-07 Gmail 수신. 가짜 Gmail 서비스로 시험한다 (실제 메일함을 읽지 않음)."""

import base64
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest

from app.b1_select.collect.sources import gmail_inbox
from app.core.gmail_client import GoogleAuthError

START, END = date(2026, 11, 16), date(2026, 11, 22)


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode().rstrip("=")


MSG = {
    "id": "m1",
    "internalDate": str(1794963600 * 1000),  # 2026-11-18 10:00 KST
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

    def getProfile(self, **kw: Any) -> _Req:  # noqa: N802 - Gmail API 이름 그대로
        return _Req({"emailAddress": "practice@example.com"})


def test_empty_query_reads_nothing() -> None:
    r = gmail_inbox.collect(1, START, END, {})
    assert r.status == "manual" and r.items == [] and "GMAIL_INBOX_QUERY" in r.message


def test_reads_matching_mail_in_period(monkeypatch: pytest.MonkeyPatch) -> None:
    msgs = _Messages()
    monkeypatch.setenv(gmail_inbox.QUERY_ENV, "from:news@example.go.kr")
    monkeypatch.setattr(gmail_inbox, "_service", lambda: _Service(msgs))
    r = gmail_inbox.collect(1, START, END, {})
    assert r.status == "ok" and len(r.items) == 1
    # 11/16 00:00 KST = 1794754800, 11/23 00:00 KST = 1795359600 (날짜 표기가 아니라 초)
    assert msgs.queries == ["(from:news@example.go.kr) after:1794754800 before:1795359600"]
    item = r.items[0]
    assert item.title == "[가상] 수입식품 주간 소식" and item.source.value == "gmail_inbox"
    assert item.posted_at == date(2026, 11, 18)
    assert item.body.startswith("보낸 사람: news@example.go.kr\n가상 공지")
    assert "둘째 줄" in item.body
    assert item.url == "https://mail.google.com/mail/?authuser=practice%40example.com#all/m1"


def test_period_uses_kst_midnight() -> None:
    """월요일 00:00~17:00(KST) 메일이 빠지거나 다음 주 월요일 오전 메일이 섞이지 않게,
    기간 경계는 한국 시간 자정이어야 한다 (Gmail 날짜 표기는 미국 태평양 시간 자정)."""
    kst, utc = timezone(timedelta(hours=9)), UTC
    after = gmail_inbox.kst_seconds(START)
    before = gmail_inbox.kst_seconds(END + timedelta(days=1))
    assert datetime.fromtimestamp(after, utc) == datetime(2026, 11, 15, 15, tzinfo=utc)
    monday_9am = int(datetime(2026, 11, 16, 9, tzinfo=kst).timestamp())
    next_monday_9am = int(datetime(2026, 11, 23, 9, tzinfo=kst).timestamp())
    sunday_late = int(datetime(2026, 11, 22, 23, 59, tzinfo=kst).timestamp())
    assert after <= monday_9am < before  # 첫날 오전 메일 포함
    assert after <= sunday_late < before  # 마지막 날 밤 메일 포함
    assert not next_monday_9am < before  # 다음 주 월요일 오전은 제외


def test_query_keeps_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(gmail_inbox.QUERY_ENV, 'from:news@example.go.kr subject:"#공지"')
    assert gmail_inbox.query() == 'from:news@example.go.kr subject:"#공지"'


def test_link_without_account() -> None:
    assert gmail_inbox.mail_link("m9", None) == "https://mail.google.com/mail/u/0/#all/m9"


def test_missing_permission_fails_softly(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_scope() -> Any:
        raise GoogleAuthError("권한 없음(gmail.readonly)")

    monkeypatch.setenv(gmail_inbox.QUERY_ENV, "from:news@example.go.kr")
    monkeypatch.setattr(gmail_inbox, "_service", no_scope)
    r = gmail_inbox.collect(1, START, END, {})
    assert r.status == "failed" and "Gmail 읽기 권한 필요" in r.message
