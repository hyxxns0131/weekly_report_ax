"""B1-02 수입식품 부적합 (정보마루 화면 읽기) + 회수·판매중지 (공식 Open API).

두 곳을 같이 읽고 결과를 합친다. 한쪽이 실패해도 다른 쪽 결과는 남긴다.

1) 정보마루 수입식품 부적합 목록 https://impfood.mfds.go.kr/CFCEE01F01/getList (화면 읽기)
   - 통관 단계 수입검사 부적합. 공개 Open API가 없다(기존 도구 import_failures.py도 화면 읽기).
   - 목록 한 칸에 제품명(한·영) · 제품구분 · 품목명 · 제조국가 · 제조/수출회사 · 위반내역 ·
     처리기관 · 부적합일자가 다 있어 상세 화면은 열지 않는다.
   - 기구·용기포장은 품목명이 재질(예: 폴리프로필렌)이라, 검역 이력의 재질 키워드와 그대로 맞는다.
   - 제품구분(srchClassCd)은 sources.json site.class_codes. ""=전체, 6=기구또는용기.포장
     (1 농·임산물, 2 수산물, 3 축산물, 4 가공식품, 5 식품첨가물, 7 건강기능식품).
   - 근거: robots.txt 없음(2026-12-01 확인), 담당자 결정. 요청 간격은 web.get을 따른다.
2) 회수·판매중지 (공공데이터포털 API, api_client): 국내 유통 단계 회수. 해외 제조사·제조국 칸 없음.
   12-11 사용자 결정: 통관 부적합과 섞여 보이지 않게 제목·제품명 앞에 "[국내 회수]"를 붙인다
   (카드·메일은 제품명을 먼저 쓰므로 제품명 칸에도 붙여야 보인다).
   12-11 KHW 요청: sources.json api.enabled=false면 회수 API를 건너뛴다(지우지 않고 끄기,
   시연 속도). 꺼져 있으면 '수동 업로드' 안내도 내지 않는다. 지울지는 SAMC 답(#73) 뒤에 정한다.

mode=demo면 samples/b1_input/demo/impfood_unfit.json만 읽는다.
"""

import re
from collections.abc import Callable
from datetime import date
from typing import Any
from urllib.parse import quote, urlencode

from app.b1_select.collect import api_client, impfood_site, web
from app.b1_select.collect.base import CollectResult, make_id, rows_to_result

SOURCE_ID = "impfood_unfit"
LIST_PATH = "/CFCEE01F01/getList"
PAGE_SIZE = "50"  # 전체 구분은 한 주에 20~30건이라 쪽당 50건으로 읽는다
CLASS_NAMES = {"": "전체", "6": "기구"}

ROW = re.compile(r"<h4 style.*?</dl>", re.S)
TITLE_KO = re.compile(r'title="제품한글명">([^<]*)<')
TITLE_EN = re.compile(r'title="제품영문명">([^<]*)<')
FIELD = re.compile(r'<strong>([^<]+)</strong>\s*<span title="([^"]*)">([^<]*)')
ROW_ID = re.compile(r'id="(\d{10,})"')
# 화면 칸 이름 → table_mapper 열 이름 (extract/table_mapper.COLUMN_MAP)
LABELS = {
    "제품구분": "제품구분",
    "품목명": "식품유형/품목명",
    "제조국가": "제조국가",
    "제조/수출회사": "제조/수출회사",
    "위반내역(시험항목/기준/결과)": "위반내역",
    "처리기관": "처리기관",
    "부적합일자": "부적합일자",
    "제조일자/소비기한": "제조일자/소비기한",
}


def _value(title: str, text: str) -> str:
    """화면 글자를 쓴다. title 속성이 그 글자로 시작하는 더 긴 값이면(잘린 표시) title을 쓴다.
    "제조국가"처럼 title에 칸 이름만 든 칸이 있어 길이만으로 고르면 안 된다."""
    t, v = impfood_site.to_text(title), impfood_site.to_text(text)
    if not v:
        return t
    return t if len(t) > len(v) and t.startswith(v) else v


def parse_rows(html: str) -> list[dict[str, Any]]:
    """목록 HTML → 행 목록 (collect/base.py 행 형식)."""
    rows: list[dict[str, Any]] = []
    for block in ROW.findall(html):
        ko, en = TITLE_KO.search(block), TITLE_EN.search(block)
        fields: dict[str, str] = {}
        shown_violation = ""  # 화면에 보이는 위반내역 글자 (원문 링크 글자 찾기용, 12-12)
        if en and en.group(1).strip():
            fields["제품명(영문)"] = impfood_site.to_text(en.group(1))
        for label, title, text in FIELD.findall(block):
            name = LABELS.get(label.strip())
            value = _value(title, text)
            if name and value:
                fields[name] = value
            if name == "위반내역":
                shown_violation = _whole_words(impfood_site.to_text(text))
        title = impfood_site.to_text(ko.group(1)) if ko else fields.get("제품명(영문)", "")
        day = fields.get("부적합일자")
        if not title or not day:
            continue
        rid = ROW_ID.search(block)
        rows.append(
            {
                "title": title,
                "posted_at": day,
                "url": f"{impfood_site.BASE}{LIST_PATH}",
                "key": f"site-{rid.group(1)}" if rid else None,
                # 원문 링크가 카드 전체를 보이게 찾을 글자: 화면에 보이는 제품명 ~ 위반내역 (12-12)
                "find": (impfood_site.to_text(ko.group(1)) if ko else "", shown_violation),
                "fields": {"제품명": title, **fields},
            }
        )
    return rows


def _whole_words(shown: str) -> str:
    """화면 위반내역 글자에서 '…'로 잘린 끝 낱말을 뺀다 (#181 리뷰).

    낱말 반쪽은 글자 찾기(:~:text=)가 못 찾아 링크가 카드 대신 행 번호로만 간다.
    """
    text = shown.strip()
    if not text.endswith(("…", "...")):
        return text
    cut = text.rstrip("…. ").strip()
    return cut.rsplit(" ", 1)[0] if " " in cut else cut


def _fragment_text(s: str) -> str:
    """글자 찾기(:~:text=) 칸에 넣을 글자. '-'·','·'&'는 문법 기호라 꼭 바꿔 적는다."""
    return quote(" ".join(s.split()), safe="").replace("-", "%2D")


def page_url(
    page: int, class_code: str, key: str | None, find: tuple[str, str] | None = None
) -> str:
    """원문 링크: 그 글을 읽은 쪽 (12-08 사용자 요청: 2쪽에 있던 글이 1쪽으로 열리지 않게).

    쪽당 글 수(limit)와 제품구분(srchClassCd)을 수집 때와 같게 둬야 같은 쪽이 열린다.
    #행 번호를 붙여 그 쪽에서 해당 글 위치로 바로 내려간다. 이후 새 글이 올라오면 뒤로 밀릴 수 있다.

    12-12 KHW: #행 번호만 쓰면 행 번호가 카드 가운데 '위반내역' 줄에 있어서, 그 줄이 화면 맨 위로
    올라가며 제목·회색 칸이 잘렸다. 정보마루 화면은 우리가 꾸밀 수 없으므로 브라우저 글자 찾기
    (#번호:~:text=제품명,위반내역)를 붙인다. 크롬·엣지는 제품명부터 위반내역까지를 강조하고
    화면 가운데쯤으로 가져와 카드 전체가 보인다. 글자를 못 찾거나 지원하지 않는 브라우저는
    앞의 #행 번호로 예전처럼 간다.
    """
    query = urlencode({"page": page, "limit": PAGE_SIZE, "srchClassCd": class_code})
    anchor = f"#{key.removeprefix('site-')}" if key and key.startswith("site-") else ""
    start, end = find or ("", "")
    if anchor and start:
        words = _fragment_text(start) + (f",{_fragment_text(end)}" if end else "")
        anchor += f":~:text={words}"
    return f"{impfood_site.BASE}{LIST_PATH}?{query}{anchor}"


def _posts(rows: list[dict[str, Any]]) -> list[impfood_site.Post]:
    """쪽 넘김 판단용 (impfood_site.list_posts가 맨 아래 글 날짜로 멈춘다)."""
    return [
        impfood_site.Post(
            key=r["key"] or make_id(SOURCE_ID, r["title"], r["posted_at"]),
            title=r["title"],
            posted_at=date.fromisoformat(r["posted_at"]),
        )
        for r in rows
    ]


def site_rows(start: date, end: date, class_codes: list[str]) -> tuple[list[dict[str, Any]], int]:
    """정보마루 부적합 목록 → (보고 기간 행, 읽은 행 수)."""
    keep: dict[str, dict[str, Any]] = {}
    seen = 0
    for code in class_codes:
        page_rows: list[dict[str, Any]] = []
        pages = [0]  # list_posts가 1쪽부터 차례로 부른다

        def parse(
            html: str, acc: list[dict[str, Any]] = page_rows, n: list[int] = pages, c: str = code
        ) -> list[impfood_site.Post]:
            n[0] += 1
            rows = parse_rows(html)
            for r in rows:
                r["url"] = page_url(n[0], c, r["key"], r.pop("find", None))
            acc.extend(rows)
            return _posts(rows)

        found = impfood_site.list_posts(
            LIST_PATH, parse, start, end, {"srchClassCd": code, "limit": PAGE_SIZE}
        )
        seen += found.seen
        for r in page_rows:
            day = date.fromisoformat(r["posted_at"])
            k = r["key"] or make_id(SOURCE_ID, r["title"], r["posted_at"])
            if start <= day <= end:
                keep.setdefault(k, r)
    return list(keep.values()), seen


def _site_part(start: date, end: date, cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    site = cfg.get("site") or {}
    codes = [str(c) for c in site.get("class_codes", [""])]
    names = "·".join(CLASS_NAMES.get(c, c) for c in codes)
    rows, seen = site_rows(start, end, codes)
    if not rows:
        if not seen:
            raise web.CollectHttpError("정보마루 부적합 목록을 읽지 못함 (화면 구조 변경 의심)")
        return [], f"정보마루 부적합({names}) 0건 (보고 기간에 새 글 없음)"
    return rows, f"정보마루 부적합({names}) {len(rows)}건"


RECALL_MARK = "[국내 회수]"
NAME_LINE = "제품명: "


def mark_recall(result: CollectResult) -> CollectResult:
    """회수·판매중지 항목의 제목과 본문 '제품명:' 줄 앞에 [국내 회수]를 붙인다.
    id는 이미 정해져 있어 바뀌지 않는다. 이미 붙어 있으면 다시 붙이지 않는다."""

    def mark(text: str) -> str:
        return text if text.startswith(RECALL_MARK) else f"{RECALL_MARK} {text}"

    items = []
    for i in result.items:
        lines = [
            NAME_LINE + mark(ln[len(NAME_LINE) :]) if ln.startswith(NAME_LINE) else ln
            for ln in i.body.split("\n")
        ]
        items.append(i.model_copy(update={"title": mark(i.title), "body": "\n".join(lines)}))
    return result.model_copy(update={"items": items})


def collect(run_id: int, start: date, end: date, cfg: dict[str, Any]) -> CollectResult:
    if cfg.get("mode") == "demo":
        return api_client.collect(SOURCE_ID, run_id, start, end, cfg)
    parts: list[CollectResult] = []
    tasks: list[Callable[[], CollectResult]] = []
    if (cfg.get("site") or {}).get("enabled", True):

        def site() -> CollectResult:
            rows, note = _site_part(start, end, cfg)
            r = rows_to_result(SOURCE_ID, rows, run_id, start, end, label="정보마루")
            r.message = note
            return r

        tasks.append(site)
    if api_client.api_enabled(cfg):
        tasks.append(lambda: mark_recall(api_client.collect(SOURCE_ID, run_id, start, end, cfg)))
    if not tasks:
        return CollectResult(source=SOURCE_ID, status="ok", message="정보마루·회수 API 모두 꺼짐")
    for task in tasks:
        try:
            parts.append(task())
        except web.CollectHttpError as e:
            parts.append(CollectResult(source=SOURCE_ID, status="failed", message=f"실패: {e}"))
    items = [i for p in parts for i in p.items]
    ok = [p for p in parts if p.status == "ok"]
    status = "ok" if ok else ("manual" if all(p.status == "manual" for p in parts) else "failed")
    if len(parts) == 1:
        return parts[0]
    message = " · ".join(p.message for p in parts if p.message)
    return CollectResult(source=SOURCE_ID, status=status, items=items, message=message)
