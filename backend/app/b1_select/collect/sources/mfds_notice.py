"""B1-05 식약처 제개정고시·공문 (화면 읽기 2곳).

1) 정보마루 고시전문 화면의 "제개정고시 등" 탭 (아래)
2) 식약처 누리집 공고 게시판 (collect/mfds_board.py). 분야는 sources.json mfds_categories
   (기본 C1002 식품). 한쪽이 실패해도 다른 쪽 결과는 남긴다.

목록 https://impfood.mfds.go.kr/CFBDD02F01 은 한 화면에 탭 2개가 같이 온다.
    탭1 "고시"(00035): 고시 전문 최신본   → 여기서는 읽지 않는다
    탭2 "제개정고시 등"(00049): 제·개정 고시 글 → 보고 기간 글만 읽는다
상세(/CFBDD02F02)에는 개정 이유·주요 내용이 본문으로 있다. 공식 Open API는 없다.
고시번호·시행일은 법령 개정 단계(B1-12, 법제처 API)가 원문에서 따로 가져오고, 같은 개정이
두 곳에 나오면 B1-14 crosscheck가 대조한다.

mode=auto면 화면을 읽고, mode=demo면 samples/b1_input/demo/mfds_notice.json만,
mode=api면 공식 API 경로(api_client)를 쓴다.
"""

from datetime import date
from typing import Any
from urllib.parse import urlencode

from app.b1_select.collect import api_client, impfood_site, mfds_board, web
from app.b1_select.collect.base import CollectResult, demo_path, load_demo, rows_to_result
from app.b1_select.collect.impfood_site import Post

SOURCE_ID = "mfds_notice"
LIST_PATH = "/CFBDD02F01"
DETAIL_PATH = "/CFBDD02F02"
TAB_ID = "00049"  # 제개정고시 등
TAB_MARK = 'id="tab2"'
BASE_PARAMS = {"cntntsMngId1": "00035", "cntntsMngId2": TAB_ID, "active": TAB_ID}


def parse_list(html: str) -> list[Post]:
    """탭2 부분만 읽는다 (탭1 고시 전문 목록이 섞이지 않게). 탭이 없으면 빈 목록."""
    i = html.find(TAB_MARK)
    return impfood_site.parse_posts(html[i:]) if i != -1 else []


def detail_params(key: str) -> dict[str, str]:
    return {"cntntsSn": key, **BASE_PARAMS, "tab2Page": "1", "tab2Limit": "10"}


def _row(p: Post) -> dict[str, Any]:
    params = detail_params(p.key)
    text = impfood_site.detail_text(impfood_site.get_html(DETAIL_PATH, params))
    return {
        "title": p.title,
        "posted_at": p.posted_at.isoformat(),
        "url": f"{impfood_site.BASE}{DETAIL_PATH}?{urlencode(params)}",
        "key": p.key,
        "body": text,
    }


def _amendments(start: date, end: date) -> tuple[list[dict[str, Any]], str, bool]:
    """정보마루 제개정고시 탭 → (행, 안내 문구, 실패 여부)."""
    found = impfood_site.list_posts(
        LIST_PATH, parse_list, start, end, BASE_PARAMS, page_key="tab2Page", limit_key="tab2Limit"
    )
    if not found.posts:
        return [], "제개정고시: " + impfood_site.empty_message(found), not found.seen
    rows, failed = impfood_site.read_details(found.posts, _row)
    extra = impfood_site.notes(found, failed)
    note = f"정보마루 제개정고시 {len(rows)}건" + (f" ({extra})" if extra else "")
    return rows, note, not rows


def _gongo(start: date, end: date, cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], str, bool]:
    """식약처 공고 게시판 → (행, 안내 문구, 실패 여부)."""
    cats = [str(c) for c in cfg.get("mfds_categories") or mfds_board.DEFAULT_CATEGORIES]
    names = "·".join(mfds_board.CATEGORY_NAMES.get(c, c) for c in cats)
    found = mfds_board.list_posts(start, end, cats)
    if not found.posts:
        if not found.seen:
            return [], f"식약처 공고({names}): 목록을 읽지 못함 (화면 구조 변경 의심)", True
        return [], f"식약처 공고({names}) 0건 (새 글 없음 · 최근 글 {found.latest})", False
    rows, failed = impfood_site.read_details(found.posts, mfds_board.row)
    extra = impfood_site.notes(found, failed)
    note = f"식약처 공고({names}) {len(rows)}건" + (f" ({extra})" if extra else "")
    return rows, note, not rows


def collect(run_id: int, start: date, end: date, cfg: dict[str, Any]) -> CollectResult:
    if cfg.get("mode") == "demo":
        return load_demo(SOURCE_ID, demo_path(cfg), run_id, start, end)
    if cfg.get("mode") == "api":
        return api_client.collect(SOURCE_ID, run_id, start, end, cfg)
    rows: list[dict[str, Any]] = []
    notes: list[str] = []
    failed = 0
    for part in (lambda: _amendments(start, end), lambda: _gongo(start, end, cfg)):
        try:
            got, note, bad = part()
        except web.CollectHttpError as e:
            got, note, bad = [], f"수집 실패: {e}", True
        rows += got
        notes.append(note)
        failed += bad
    message = " · ".join(notes)
    if not rows:
        status = "failed" if failed == 2 else "ok"
        return CollectResult(source=SOURCE_ID, status=status, message=message)
    result = rows_to_result(SOURCE_ID, rows, run_id, start, end, label="식약처")
    result.message = message
    return result
