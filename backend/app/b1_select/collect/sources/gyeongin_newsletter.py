"""B1-06 경인지방식약청 수입검사 뉴스레터 (누리집 게시판 읽기).

뉴스레터는 한 달에 한 번 경인청 공지사항 게시판에 올라오고, 내용은 첨부(hwpx)에 있다.
목록 https://www.mfds.go.kr/brd/m_841/list.do (경인청 > 알림 > 공지사항, board_id=rgn0003)
- 공지사항에는 의료기기·컨슈머 뉴스레터 등 다른 글도 섞여 있어 제목으로 거른다
  (sources.json title_words, 기본 "수입검사 뉴스레터".
  예: "경인식약청 11월 수입검사 뉴스레터(92호)").
- 목록 한 줄: 제목 링크(view.do?seq=글 번호) · 기관명 · 첨부 이름 · 등록일(right_column).
- 상세 view.do?seq=…: 안내 몇 줄 + 첨부. hwpx 첨부는 collect/hwpx.py로 글자를 꺼내 본문에 붙인다.
  다른 형식(hwp·pdf) 첨부는 이름만 남기고 "원문 확인 필요"로 둔다.
- 화면에는 "금주 n건"으로 보인다(월 1회 발간이라 뉴스레터가 없는 주는 금주 0건).
- 근거: robots.txt "User-agent: * Allow: /" (www.mfds.go.kr, 2026-12-01 확인). 요청 간격은 web.get.
이전에는 SAMC 메일함(Gmail 구독)에서 읽었다.
게시판에 같은 글이 올라와 크롤링으로 바꿨다(2026-12-02).

mode=demo: samples/b1_input/demo/gyeongin_newsletter.json · mode=api: 공식 API 경로(api_client)
"""

import html
import re
from datetime import date
from typing import Any
from urllib.parse import urlencode

from app.b1_select.collect import api_client, hwpx, impfood_site, mfds_board, web
from app.b1_select.collect.base import CollectResult, demo_path, load_demo, rows_to_result
from app.b1_select.collect.impfood_site import Post

SOURCE_ID = "gyeongin_newsletter"
BOARD = "https://www.mfds.go.kr/brd/m_841"
LIST_URL = f"{BOARD}/list.do"
VIEW_URL = f"{BOARD}/view.do"
DEFAULT_TITLE_WORDS = ["수입검사 뉴스레터"]
LIST_ITEM = re.compile(
    r'view\.do\?seq=(\d+)[^"]*"\s+class="title"[^>]*>(.*?)</a>'
    r'.*?class="right_column">\s*(\d{4}-\d{2}-\d{2})',
    re.S,
)
ATTACHMENT = re.compile(r'<strong>([^<]+)</strong>\s*<a href="\./(down\.do\?[^"]+)"')


def parse_list(html_text: str) -> list[Post]:
    """목록 전체 (제목으로 거르기 전). 쪽 넘김은 맨 아래 글 날짜로 멈추므로 여기서 거르지 않는다."""
    return [
        Post(key=k, title=impfood_site.to_text(t), posted_at=date.fromisoformat(d))
        for k, t, d in LIST_ITEM.findall(html_text)
    ]


def attachments(html_text: str) -> list[tuple[str, str]]:
    """상세 화면 첨부 → (파일 이름, 내려받기 주소)."""
    return [
        (impfood_site.to_text(name), f"{BOARD}/{html.unescape(path)}")
        for name, path in ATTACHMENT.findall(html_text)
    ]


def view_url(key: str) -> str:
    return f"{VIEW_URL}?{urlencode({'seq': key})}"


def row(p: Post) -> dict[str, Any]:
    page = impfood_site.get_html(VIEW_URL, {"seq": p.key})
    parts = ["출처: 경인청 공지사항 (수입검사 뉴스레터)", mfds_board.detail_text(page)]
    unread: list[str] = []
    for name, url in attachments(page):
        if not name.lower().endswith(".hwpx"):
            unread.append(name)
            continue
        try:
            parts.append(f"[첨부] {name}\n{hwpx.text(web.get(url).content)}")
        except (web.CollectHttpError, hwpx.HwpxError):
            unread.append(name)
    if unread:
        parts.append("첨부 못 읽음(원문 확인 필요): " + ", ".join(unread))
    return {
        "title": p.title,
        "posted_at": p.posted_at.isoformat(),
        "url": view_url(p.key),
        "key": f"gyeongin-{p.key}",
        "body": "\n".join(x for x in parts if x),
    }


def collect(run_id: int, start: date, end: date, cfg: dict[str, Any]) -> CollectResult:
    mode = cfg.get("mode")
    if mode == "demo":
        return load_demo(SOURCE_ID, demo_path(cfg), run_id, start, end)
    if mode == "api":
        return api_client.collect(SOURCE_ID, run_id, start, end, cfg)
    words = [str(w) for w in cfg.get("title_words") or DEFAULT_TITLE_WORDS]
    try:
        found = impfood_site.list_posts(LIST_URL, parse_list, start, end)
    except web.CollectHttpError as e:
        return CollectResult(source=SOURCE_ID, status="failed", message=f"실패: {e}")
    if not found.seen:
        return CollectResult(
            source=SOURCE_ID,
            status="failed",
            message="경인청 공지사항 목록을 읽지 못함 (화면 구조 변경 의심) → 수동 업로드",
        )
    posts = [p for p in found.posts if any(w in p.title for w in words)]
    rows, failed = impfood_site.read_details(posts, row)
    result = rows_to_result(SOURCE_ID, rows, run_id, start, end, label="경인청 게시판")
    if result.status != "ok":
        return result
    message = f"게시판 금주 {len(result.items)}건"
    if not result.items:
        message += " (뉴스레터는 월 1회 발간)"
    note = impfood_site.notes(found, failed)
    result.message = f"{message} · {note}" if note else message
    return result
