"""B1-07 Gmail 수신(식약처 뉴스레터·공문) → RawItem.

- .env의 GMAIL_INBOX_QUERY(Gmail 검색식, 예: `from:news@example.go.kr`)에 맞는 메일 중
  보고 기간(start~end)에 받은 것만 읽는다. 검색식이 비어 있으면 아무것도 읽지 않는다
  (받은편지함 전체를 읽지 않기 위해).
- 권한: Gmail 읽기(core/gmail_client.py의 GMAIL_READ). 이 권한이 들어오기 전에 만든 token.json이면
  다시 로그인해야 한다. 없으면 "권한 필요"로 실패를 알리고 다른 출처는 계속한다.
- 메일 본문은 로컬 DB에만 둔다. 서버 DB(Supabase)·드라이브에는 올리지 않는다
  (공문에 내부 내용이 섞일 수 있어서).
- 기간은 한국 시간 자정 기준 초(after:/before:)로 검색한다 (search_query 참고).
- 첨부파일(hwp·pdf)은 아직 읽지 않는다. 본문만 읽는다 (다음 작업).
"""

import base64
import html
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from app.b1_select.collect.base import CollectResult, make_id
from app.core.config import get_settings
from app.core.gmail_client import GMAIL_READ, GoogleAuthError, get_credentials
from app.core.schema import RawItem, Source
from app.core.storage.local_db import now_kst

SOURCE_ID = "gmail_inbox"
QUERY_ENV = "GMAIL_INBOX_QUERY"
MAX_MESSAGES = 100
MAX_BODY = 20000
KST = timezone(timedelta(hours=9))


def query() -> str:
    """검색식. .env의 메모(# …) 지우기는 .env 읽는 쪽(python-dotenv)에 맡긴다.
    여기서 #을 자르면 subject:"#공지" 같은 검색식이 잘린다."""
    get_settings()  # .env → os.environ
    return os.environ.get(QUERY_ENV, "").strip()


def kst_seconds(day: date) -> int:
    """그날 00:00 KST를 유닉스 초로."""
    return int(datetime(day.year, day.month, day.day, tzinfo=KST).timestamp())


def search_query(base: str, start: date, end: date) -> str:
    """Gmail 검색식 + 기간 [시작일 00:00 KST, 끝난 다음 날 00:00 KST).

    after:2026/11/16 같은 날짜 표기는 Gmail이 미국 태평양 시간 자정으로 읽어서, 월요일 오전
    (한국 시간) 메일이 빠지고 다음 주 월요일 오전 메일이 섞인다. 그래서 초 단위로 넣는다.
    """
    after, before = kst_seconds(start), kst_seconds(end + timedelta(days=1))
    return f"({base}) after:{after} before:{before}"


def mail_link(message_id: str, account: str | None) -> str:
    """구글 계정이 여러 개 로그인된 브라우저에서도 이 계정 메일함이 열리게 authuser를 붙인다."""
    if account:
        return f"https://mail.google.com/mail/?authuser={quote(account)}#all/{message_id}"
    return f"https://mail.google.com/mail/u/0/#all/{message_id}"


def _service() -> Any:
    from googleapiclient.discovery import build

    return build("gmail", "v1", credentials=get_credentials([GMAIL_READ]), cache_discovery=False)


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def _strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</tr>|</div>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", text)).strip()


def body_text(payload: dict[str, Any]) -> str:
    """text/plain을 먼저, 없으면 text/html을 글로 바꿔 쓴다."""
    plain: list[str] = []
    rich: list[str] = []
    stack = [payload]
    while stack:
        part = stack.pop(0)
        stack.extend(part.get("parts", []))
        data = part.get("body", {}).get("data")
        if not data:
            continue
        mime = part.get("mimeType", "")
        if mime == "text/plain":
            plain.append(_decode(data))
        elif mime == "text/html":
            rich.append(_strip_html(_decode(data)))
    return ("\n".join(plain) or "\n".join(rich)).strip()


def to_item(msg: dict[str, Any], run_id: int, account: str | None = None) -> RawItem:
    headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
    received = datetime.fromtimestamp(int(msg.get("internalDate", "0")) / 1000, tz=KST)
    sender = headers.get("from", "")
    text = body_text(msg.get("payload", {})) or msg.get("snippet", "")
    return RawItem(
        id=make_id(SOURCE_ID, msg["id"]),
        run_id=run_id,
        source=Source.gmail_inbox,
        title=headers.get("subject", "(제목 없음)"),
        body=f"보낸 사람: {sender}\n{text}"[:MAX_BODY],
        posted_at=received.date(),
        url=mail_link(msg["id"], account),
        collected_at=now_kst(),
    )


def collect(run_id: int, start: date, end: date, cfg: dict[str, Any]) -> CollectResult:
    base = query()
    if not base:
        msg = f"{QUERY_ENV}(받을 메일 검색식)가 비어 있어 읽지 않음 → .env에 발신 주소 조건 입력"
        return CollectResult(source=SOURCE_ID, status="manual", message=msg)
    try:
        svc = _service()
    except GoogleAuthError as e:
        return CollectResult(
            source=SOURCE_ID, status="failed", message=f"Gmail 읽기 권한 필요: {e}"
        )
    try:
        account: str | None = svc.users().getProfile(userId="me").execute().get("emailAddress")
    except Exception:  # noqa: BLE001 - 링크용 계정 주소만 못 얻으면 기본 링크를 쓴다
        account = None
    users = svc.users().messages()
    ids: list[str] = []
    token: str | None = None
    while len(ids) < MAX_MESSAGES:
        res = users.list(
            userId="me", q=search_query(base, start, end), maxResults=50, pageToken=token
        ).execute()
        ids += [m["id"] for m in res.get("messages", [])]
        token = res.get("nextPageToken")
        if not token:
            break
    items = [
        to_item(users.get(userId="me", id=i, format="full").execute(), run_id, account)
        for i in ids[:MAX_MESSAGES]
    ]
    return CollectResult(
        source=SOURCE_ID, status="ok", items=items, message=f"Gmail {len(items)}건"
    )
