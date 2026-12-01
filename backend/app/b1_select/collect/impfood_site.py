"""수입식품정보마루(impfood.mfds.go.kr) 게시판 읽기 공통 (B1-03~05 크롤링).

정보마루 게시판 대부분은 공개 Open API가 없어 화면(HTML)을 읽는다.
- 근거: robots.txt 없음(막아 둔 경로 없음, 2026-12-01 확인). 담당자 결정으로 켜 둔다.
- 요청 간격·User-Agent는 web.get을 따른다(COLLECT_DELAY_SEC, COLLECT_USER_AGENT).
- 목록은 최신 글이 위에 온다. 한 쪽의 맨 아래 글이 보고 기간보다 오래되면 멈춘다
  (맨 위 고정 공지가 오래된 날짜여도 멈추지 않게 맨 아래 글로 본다). 최대 MAX_PAGES쪽.
- HTML 해석은 파이썬 기본 html.parser만 쓴다(새 라이브러리 없음).
"""

import re
from collections.abc import Callable
from datetime import date
from html.parser import HTMLParser
from typing import Any

from pydantic import BaseModel

from app.b1_select.collect import web

BASE = "https://impfood.mfds.go.kr"
MAX_PAGES = 5
PAGE_SIZE = "10"
# 게시판 목록 한 줄: fnCntntsDetail('글 번호') 링크 + 등록일 (검사지시·정책소식·고시전문이 같은 틀)
LIST_ITEM = re.compile(
    r"fnCntntsDetail\(&#39;(\d+)&#39;\)\">(.*?)</a>.*?class=\"reg_date\"[^>]*>(\d{4}-\d{2}-\d{2})",
    re.S,
)
BLOCK_TAGS = {"br", "p", "div", "li", "tr", "dt", "dd", "h1", "h2", "h3", "h4", "table"}


class Post(BaseModel):
    key: str  # 사이트 글 번호
    title: str
    posted_at: date


def get_html(path: str, params: dict[str, str] | None = None) -> str:
    """path는 정보마루 주소 뒤쪽("/CFCII02F01"). http로 시작하면 그 주소 그대로 (식약처 누리집)."""
    url = path if path.startswith("http") else BASE + path
    return web.get(url, params).text


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self.skip = max(self.skip - 1, 0)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def to_text(html: str) -> str:
    """HTML → 줄 단위 글. 줄마다 앞뒤 공백을 지우고 빈 줄은 뺀다."""
    p = _Text()
    p.feed(html)
    lines = (" ".join(line.split()) for line in "".join(p.parts).replace("\xa0", " ").split("\n"))
    return "\n".join(line for line in lines if line)


def section(html: str, start_marker: str, end_marker: str) -> str:
    """start_marker가 든 태그 바로 뒤부터 end_marker 앞까지. 없으면 빈 글."""
    i = html.find(start_marker)
    if i == -1:
        return ""
    i = html.find(">", i) + 1
    j = html.find(end_marker, i)
    return html[i : j if j != -1 else len(html)]


def parse_posts(html: str) -> list[Post]:
    """게시판 목록 HTML → 글 목록 (사이트 순서 그대로, 최신 글이 위)."""
    return [
        Post(key=k, title=to_text(t), posted_at=date.fromisoformat(d))
        for k, t, d in LIST_ITEM.findall(html)
    ]


def detail_text(html: str) -> str:
    """상세 화면 본문(+ 첨부 파일 이름). 이전글·다음글 목록은 뺀다."""
    return to_text(section(html, 'class="board_body"', "board_view_paging"))


class PostList(BaseModel):
    posts: list[Post]  # 보고 기간 글
    seen: int  # 목록에서 읽은 글 수 (0이면 화면 구조가 바뀌었을 수 있음)
    latest: date | None  # 목록의 가장 최근 글 날짜
    more: bool = False  # MAX_PAGES쪽까지 읽고도 보고 기간 시작에 못 닿음 (더 있을 수 있음)


def list_posts(
    path: str,
    parse: Callable[[str], list[Post]],
    start: date,
    end: date,
    params: dict[str, str] | None = None,
    page_key: str = "page",
    limit_key: str = "limit",
) -> PostList:
    """보고 기간(start~end)에 올라온 글 목록. 같은 글 번호는 한 번만.

    page_key·limit_key: 쪽 번호·쪽당 글 수 칸 이름 (고시전문 탭은 tab2Page·tab2Limit).
    """
    out: dict[str, Post] = {}
    seen = 0
    latest: date | None = None
    more = False
    for page in range(1, MAX_PAGES + 1):
        query = {page_key: str(page), limit_key: PAGE_SIZE, **(params or {})}
        posts = parse(get_html(path, query))
        seen += len(posts)
        for p in posts:
            latest = max(latest, p.posted_at) if latest else p.posted_at
            if start <= p.posted_at <= end:
                out.setdefault(p.key, p)
        if not posts or posts[-1].posted_at < start:
            break
        more = page == MAX_PAGES  # 마지막 쪽 맨 아래 글도 기간 안이면 그 뒤가 남아 있을 수 있다
    return PostList(posts=list(out.values()), seen=seen, latest=latest, more=more)


MORE_NOTE = f"{MAX_PAGES}쪽까지 읽음, 더 있을 수 있음 → 사이트 확인"


def read_details(
    posts: list[Post], row_of: Callable[[Post], dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    """글마다 상세를 읽는다. 한 글을 못 읽어도 나머지는 계속한다. (행, 못 읽은 글 제목)."""
    rows: list[dict[str, Any]] = []
    failed: list[str] = []
    for p in posts:
        try:
            rows.append(row_of(p))
        except web.CollectHttpError:
            failed.append(p.title)
    return rows, failed


def notes(found: PostList, failed: list[str]) -> str:
    """수집 메시지 뒤에 붙일 안내 (상세 못 읽은 글 · 더 있을 수 있음). 없으면 빈 글."""
    out: list[str] = []
    if failed:
        out.append(f"상세 못 읽음 {len(failed)}건: " + ", ".join(failed[:3]))
    if found.more:
        out.append(MORE_NOTE)
    return " · ".join(out)


def empty_message(found: PostList) -> str:
    if not found.seen:
        return "정보마루 목록을 읽지 못함 (화면 구조 변경 의심) → 수동 업로드"
    return f"정보마루 0건 (보고 기간에 새 글 없음 · 최근 글 {found.latest})"
