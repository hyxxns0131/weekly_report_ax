"""B1-07 Gmail 수신(식약처 뉴스레터·공문) → RawItem.

- .env의 GMAIL_INBOX_QUERY(Gmail 검색식, 예: `from:news@example.go.kr`)에 맞는 메일 중
  보고 기간(start~end)에 받은 것만 읽는다. 검색식이 비어 있으면 아무것도 읽지 않는다
  (받은편지함 전체를 읽지 않기 위해).
- 권한: Gmail 읽기(core/gmail_client.py의 GMAIL_READ). 이 권한이 들어오기 전에 만든 token.json이면
  다시 로그인해야 한다. 없으면 "권한 필요"로 실패를 알리고 다른 출처는 계속한다.
- 메일 본문은 로컬 DB에만 둔다. 서버 DB(Supabase)·드라이브에는 올리지 않는다
  (공문에 내부 내용이 섞일 수 있어서).
"""

import base64
import html
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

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
    get_settings()  # .env → os.environ
    return os.environ.get(QUERY_ENV, "").split("#")[0].strip()


def search_query(base: str, start: date, end: date) -> str:
    """Gmail 검색식 + 기간. before는 그날을 빼므로 end 다음 날을 쓴다."""
    after, before = start.strftime("%Y/%m/%d"), (end + timedelta(days=1)).strftime("%Y/%m/%d")
    return f"({base}) after:{after} before:{before}"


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


def to_item(msg: dict[str, Any], run_id: int) -> RawItem:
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
        url=f"https://mail.google.com/mail/u/0/#all/{msg['id']}",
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
        to_item(users.get(userId="me", id=i, format="full").execute(), run_id)
        for i in ids[:MAX_MESSAGES]
    ]
    return CollectResult(
        source=SOURCE_ID, status="ok", items=items, message=f"Gmail {len(items)}건"
    )
