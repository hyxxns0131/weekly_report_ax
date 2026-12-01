"""B1-03 통관단계 검사지시 (정보마루 화면 읽기).

목록 https://impfood.mfds.go.kr/CFCII02F01 에서 보고 기간 글을 고르고, 글마다 상세
(/CFCII02F02/getCntntsDetail?cntntsSn=…)를 열어 본문을 읽는다. 공식 Open API는 없다
(2026-11-26 검색). 본문은 짧은 글이라 AI 없이 규칙으로 칸을 뽑는다.
    ○ 해외제조업소 : RADACINI WINES SRL (MD000000013)   → 제조/수출회사 (업소 코드 뺌)
    ○ 식품유형 : 과실주                                   → 식품유형
    ○ 검사지시 : 원재료 확인 및 현장검사                  → 검사항목
제조국은 제목의 "○○산"에서 얻는다. 못 찾은 칸은 비워 두고 화면에 "확인 필요"로 보인다.
mode=auto면 화면을 읽고, mode=demo면 samples/b1_input/demo/impfood_inspection.json만,
mode=api면 공식 API 경로(api_client)를 쓴다.
"""

import re
from datetime import date
from typing import Any

from app.b1_select.collect import api_client, impfood_site
from app.b1_select.collect.base import CollectResult, demo_path, load_demo, rows_to_result
from app.b1_select.collect.impfood_site import Post

SOURCE_ID = "impfood_inspection"
LIST_PATH = "/CFCII02F01"
DETAIL_PATH = "/CFCII02F02/getCntntsDetail"

FIELD = re.compile(r"^[○ㅇ·•*\-\s]*([^:：\n]{2,20}?)\s*[:：]\s*(.+)$", re.M)
MAKER_CODE = re.compile(r"\s*\([A-Z]{2}\d{6,}\)\s*$")
ORIGIN = re.compile(r"^\s*([가-힣]{2,10})산\s+(.+?)\s*(검사\s*(강화|지시)|$)")
LABELS = {  # 칸 이름은 띄어쓰기를 지우고 비교한다 ("품 목", "검사 항목")
    "제조/수출회사": ("제조업소", "수출회사", "제조회사", "수출업소", "제조사"),
    "제품명": ("제품명",),
    "식품유형": ("식품유형", "품목", "대상품목"),
    "검사항목": ("검사지시", "검사내용", "검사항목", "검사방법"),
}
# 두 글자 이름("품목")은 칸 이름이 똑같을 때만 ("품목제조보고번호"가 식품유형으로 잡히지 않게)
EXACT_LEN = 2


def _label_hit(key: str, word: str) -> bool:
    return key == word if len(word) <= EXACT_LEN else word in key


def parse_list(html: str) -> list[Post]:
    return impfood_site.parse_posts(html)


def parse_detail(html: str) -> str:
    return impfood_site.detail_text(html)


def fields_of(title: str, text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for label, value in FIELD.findall(text):
        key = "".join(label.split())
        for name, words in LABELS.items():
            if name not in out and any(_label_hit(key, w) for w in words):
                v = value.strip()
                out[name] = MAKER_CODE.sub("", v) if name == "제조/수출회사" else v
                break
    m = ORIGIN.match(title)
    if m:
        out["제조국가"] = m.group(1)
        # 본문에 식품유형이 없으면 제목의 품목("일본산 카레 검사강화" → 카레). 누락 방지
        out.setdefault("식품유형", m.group(2).strip())
    return out


def _row(p: Post) -> dict[str, Any]:
    text = parse_detail(impfood_site.get_html(DETAIL_PATH, {"cntntsSn": p.key}))
    return {
        "title": p.title,
        "posted_at": p.posted_at.isoformat(),
        "url": f"{impfood_site.BASE}{DETAIL_PATH}?cntntsSn={p.key}",
        "key": p.key,
        "body": text,
        "fields": fields_of(p.title, text),
    }


def collect(run_id: int, start: date, end: date, cfg: dict[str, Any]) -> CollectResult:
    if cfg.get("mode") == "demo":
        return load_demo(SOURCE_ID, demo_path(cfg), run_id, start, end)
    if cfg.get("mode") == "api":  # 공식 API가 생기면 sources.json mode만 바꾼다
        return api_client.collect(SOURCE_ID, run_id, start, end, cfg)
    found = impfood_site.list_posts(LIST_PATH, parse_list, start, end)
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
