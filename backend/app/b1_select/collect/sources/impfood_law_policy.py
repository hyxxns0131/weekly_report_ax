"""B1-04 수입식품 관련법령·정책소식 (정보마루 화면 읽기).

목록 https://impfood.mfds.go.kr/CFBBB01F01 (정책소식 게시판)에서 보고 기간 글을 고르고,
글마다 상세(/CFBBB01F02/getCntntsDetail)를 열어 본문과 첨부 파일 이름을 읽는다.
공식 Open API는 없다(2026-11-26 검색). 게시판에는 식품안심업소 현황 같은 무관한 글도 섞여 있어
관련 여부는 선별(B1-08)이 정한다. 첨부(hwpx·pdf) 내용은 아직 읽지 않는다(다음 작업).

mode=auto면 화면을 읽고, mode=demo면 samples/b1_input/demo/impfood_law_policy.json만,
mode=api면 공식 API 경로(api_client)를 쓴다.
법령 개정 자체는 법령 개정 단계(B1-12, 법제처 OPEN API)가 가져온다.
"""

from datetime import date
from typing import Any
from urllib.parse import urlencode

from app.b1_select.collect import api_client, impfood_site
from app.b1_select.collect.base import CollectResult, demo_path, load_demo, rows_to_result
from app.b1_select.collect.impfood_site import Post

SOURCE_ID = "impfood_law_policy"
LIST_PATH = "/CFBBB01F01"
DETAIL_PATH = "/CFBBB01F02/getCntntsDetail"
BOARD_ID = "00032"  # 정책소식 게시판 번호. 상세 주소에 없으면 사이트가 본문을 그리지 못한다


def detail_params(key: str) -> dict[str, str]:
    return {"cntntsSn": key, "cntntsMngId": BOARD_ID, "page": "1", "limit": "10"}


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


def collect(run_id: int, start: date, end: date, cfg: dict[str, Any]) -> CollectResult:
    if cfg.get("mode") == "demo":
        return load_demo(SOURCE_ID, demo_path(cfg), run_id, start, end)
    if cfg.get("mode") == "api":
        return api_client.collect(SOURCE_ID, run_id, start, end, cfg)
    found = impfood_site.list_posts(
        LIST_PATH, impfood_site.parse_posts, start, end, {"cntntsMngId": BOARD_ID}
    )
    if not found.posts:
        status = "ok" if found.seen else "failed"
        return CollectResult(
            source=SOURCE_ID, status=status, message=impfood_site.empty_message(found)
        )
    rows, failed = impfood_site.read_details(found.posts, _row)
    if not rows:
        return CollectResult(
            source=SOURCE_ID, status="failed", message=impfood_site.notes(found, failed)
        )
    result = rows_to_result(SOURCE_ID, rows, run_id, start, end, label="정보마루")
    extra = impfood_site.notes(found, failed)
    result.message += f" · {extra}" if extra else ""
    return result
