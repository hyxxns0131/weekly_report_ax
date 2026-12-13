"""식약처 누리집(www.mfds.go.kr) 공고 게시판 읽기 (B1-05, 식약처 공문).

목록 https://www.mfds.go.kr/brd/m_76/list.do (알림 > 공지/공고 > 공고, board_id=ntc0004)
- 분야(data_stts_gubun)로 거른다. C1002 식품 (기구·용기포장도 식품위생법 소관이라 여기 나온다),
  C1008 위생용품, C1001 공통 등. 고르는 분야는 sources.json mfds_notice.mfds_categories.
- 목록 한 줄: 제목 링크(view.do?seq=글 번호) · 담당부서 · 첨부 이름 · 등록일(right_column).
  맨 위 고정 공지(list_notice)도 같은 모양이라 같이 읽고, 글 번호로 한 번만 남긴다.
- 상세 view.do?seq=…: 공고 본문과 첨부 파일 이름. 첨부(hwp·pdf) 내용은 아직 읽지 않는다.
- 근거: robots.txt "User-agent: * Allow: /" (2026-12-01 확인). 요청 간격은 web.get을 따른다.
"""

import re
from datetime import date
from typing import Any
from urllib.parse import urlencode

from app.b1_select.collect import impfood_site
from app.b1_select.collect.impfood_site import Post, PostList

BOARD = "https://www.mfds.go.kr/brd/m_76"
LIST_URL = f"{BOARD}/list.do"
VIEW_URL = f"{BOARD}/view.do"
DEFAULT_CATEGORIES = ["C1002"]
CATEGORY_NAMES = {"C1001": "공통", "C1002": "식품", "C1008": "위생용품"}
LIST_ITEM = re.compile(
    r'view\.do\?seq=(\d+)[^"]*"\s+class="title"[^>]*>(.*?)</a>'
    r".*?담당부서\s*\|\s*([^<]*?)\s*</p>"
    r'.*?class="right_column">\s*(\d{4}-\d{2}-\d{2})',
    re.S,
)
NOISE = {"다운받기", "미리보기", "첨부파일 보기", "첨부파일 닫기"}


def parse_list(html: str) -> list[Post]:
    return [
        Post(key=k, title=impfood_site.to_text(t), posted_at=date.fromisoformat(d))
        for k, t, _dept, d in LIST_ITEM.findall(html)
    ]


def list_params(category: str) -> dict[str, str]:
    return {"board_id": "ntc0004", "multi_itm_seq": "0", "data_stts_gubun": category, "srchTp": "0"}


def detail_text(html: str) -> str:
    body = impfood_site.section(html, 'class="bbs_view01"', "bbs_satisfaction")
    text = impfood_site.to_text(body)
    return "\n".join(line for line in text.split("\n") if line not in NOISE)


def view_url(key: str) -> str:
    return f"{VIEW_URL}?{urlencode({'seq': key})}"


def list_posts(start: date, end: date, categories: list[str]) -> PostList:
    """분야별 목록을 읽어 보고 기간 글을 합친다 (같은 글 번호는 한 번만)."""
    out: dict[str, Post] = {}
    seen, latest = 0, None
    for cat in categories:
        found = impfood_site.list_posts(LIST_URL, parse_list, start, end, list_params(cat))
        seen += found.seen
        if found.latest:
            latest = max(latest, found.latest) if latest else found.latest
        for p in found.posts:
            out.setdefault(p.key, p)
    return PostList(posts=list(out.values()), seen=seen, latest=latest)


def row(p: Post) -> dict[str, Any]:
    text = detail_text(impfood_site.get_html(VIEW_URL, {"seq": p.key}))
    return {
        "title": p.title,
        "posted_at": p.posted_at.isoformat(),
        "url": view_url(p.key),
        "key": f"mfds-{p.key}",  # 정보마루 글 번호와 겹치지 않게
        "body": f"출처: 식약처 공고\n{text}",
    }
