"""B1-11 검역 이력(엑셀) → 용기 고객사의 제조사·재질 키워드.

- 탭 1개 = 고객사 1곳의 신고 건 또는 정밀검사 실적. 탭 이름에서 " 실적", " 실적DB" 등을 떼면
  고객사 이름이 된다. "백업" 탭과 제조사·재질 칸이 없는 탭(안내 탭 등)은 건너뛴다.
- 제조사 칸: "회사명 (해외제조업소 코드)" → 회사명만. 같은 제조사 규칙(1번)에 쓴다.
- 재질 칸: 신고용 재질 코드명(예: 금속제(불소수지도장))을 공전 재질 이름으로 바꾼다.
  도장·코팅·도금은 바탕 재질과 식품 접촉면 재질을 둘 다 키워드로 둔다
  (금속제(불소수지도장) → 금속제, 불소수지. 공전 Ⅴ.5 금속제 정의: 접촉면 재질 규격 적용).
- 원산지: 같은 고객사 신고 탭(제조사 + "CI 통화" 칸)에서 제조사별 통화를 읽어 정한다
  (config/b1/currencies.json, 12-03 사용자 결정). 한 나라 통화(CNY→중국 등)만 쓰고,
  EUR·USD처럼 나라를 정할 수 없거나 통화가 없으면 원산지 없음(None = 전 국가).
  재질이 같으면 3번, 비슷하면 4번, 원산지만 다르면 5번(검토 필요: 원산지 다름)으로 본다.
고객사 이름은 이 PC에서만 쓴다. 저장소·Supabase·LLM으로 보내지 않는다.
"""

import json
import re
from functools import lru_cache

from app.b1_select.food_type.normalize import normalize_food_type
from app.b1_select.match.customers import Customer, Keyword
from app.b1_select.match.xlsx_reader import Rows
from app.core.config import REPO_ROOT

CURRENCIES = REPO_ROOT / "backend" / "config" / "b1" / "currencies.json"
CURRENCY_HEADER = "CI 통화"  # "CI 통화 환율"은 환율 칸이라 뺀다
CURRENCY_CODE = re.compile(r"^\s*([A-Za-z]{3})\b")  # "CNY", "CNY (중국 엔화)"

TAB_SUFFIX = re.compile(r"\s*(실적\s*DB|실적)$")
SKIP_TAB = ("백업",)
MAKER_CODE = re.compile(r"\s*\([A-Z]{2}\d{6,}\)\s*$")
SPEC_NOTE = re.compile(r"\[.*?\]")
SURFACE = re.compile(r"^(.+?)\s*(도장|코팅|도금)$")
INNER_MATERIALS = {"알루미늄", "스테인레스"}  # 괄호 안에 와도 재질로 보는 이름
HEADER_ROWS = 15
PRODUCT_HEADERS = ("제품명", "모델")  # 페르소나용 대표 제품 (match/persona.py)


@lru_cache
def _currency_countries() -> dict[str, str]:
    data: dict[str, dict[str, str]] = json.loads(CURRENCIES.read_text(encoding="utf-8"))
    return data.get("countries", {})


def currency_country(cell: str) -> str | None:
    """통화 칸 → 원산지. 한 나라 통화만 (EUR·USD·빈칸 → None)."""
    m = CURRENCY_CODE.match(cell)
    return _currency_countries().get(m.group(1).upper()) if m else None


def _currency_header(rows: Rows) -> tuple[int, int, int] | None:
    """신고 탭의 (머리줄 위치, 제조사 칸, CI 통화 칸). 없으면 None."""
    for i, row in enumerate(rows[:HEADER_ROWS]):
        maker = next((c for c, v in row.items() if v.strip() == "제조사"), None)
        cur = next((c for c, v in row.items() if v.strip() == CURRENCY_HEADER), None)
        if maker is not None and cur is not None:
            return i, maker, cur
    return None


def maker_origins(book: dict[str, Rows]) -> dict[str, dict[str, list[str]]]:
    """고객사 이름 → 제조사 → 원산지 목록 (신고 탭의 CI 통화에서)."""
    out: dict[str, dict[str, list[str]]] = {}
    for tab, rows in book.items():
        name = customer_name(tab)
        head = _currency_header(rows) if name else None
        if not (name and head):
            continue
        start, maker_col, cur_col = head
        for row in rows[start + 1 :]:
            maker = maker_name(row.get(maker_col, ""))
            country = currency_country(row.get(cur_col, ""))
            if maker and country:
                found = out.setdefault(name, {}).setdefault(maker, [])
                if country not in found:
                    found.append(country)
    return out


def customer_name(tab: str) -> str | None:
    if any(w in tab for w in SKIP_TAB):
        return None
    return TAB_SUFFIX.sub("", tab).strip() or None


def maker_name(cell: str) -> str:
    return MAKER_CODE.sub("", cell).strip()


def materials(cell: str) -> list[str]:
    """신고용 재질 표기 → 공전 재질 이름 목록 (순서 유지, 중복 없음)."""
    out: list[str] = []
    text = SPEC_NOTE.sub("", cell)
    for part in re.split(r"[,/\n](?!\d)", text):  # "…-1,4-…"처럼 숫자 앞 쉼표는 나누지 않는다
        part = part.strip()
        # 메모 글("…수정 필요")은 버린다: 괄호 밖에 띄어쓰기가 있으면 재질 이름이 아니다
        if not part or re.search(r"\s", re.sub(r"\(.*?\)", "", part)):
            continue
        names = [part]
        m = re.match(r"^(.+?)\((.+)\)$", part)
        if m:
            base, inner = m.group(1).strip(), m.group(2).strip()
            surf = SURFACE.match(inner)
            names = [part] if base == "무착색유리제" else [base]
            if surf:
                names.append(surf.group(1).strip())
            elif inner in INNER_MATERIALS:
                names.append(inner)
        for n in names:
            std = normalize_food_type(n) or n
            if std not in out:
                out.append(std)
    return out


def _is_material_header(v: str) -> bool:
    """재질 칸: "재질 (…)", "재질 구분", "검체 재질". 규격 구분(깊이·용량·용도)·코드 칸은 뺀다."""
    if any(w in v for w in ("깊이", "용량", "용도", "코드")):
        return False
    return v.startswith("재질") or v == "검체 재질"


def _header(rows: Rows) -> tuple[int, int | None, list[int]] | None:
    """(머리줄 위치, 제조사 칸, 재질 칸들). 제조사·재질 칸이 없으면 None."""
    for i, row in enumerate(rows[:HEADER_ROWS]):
        maker = next((c for c, v in row.items() if v.startswith("제조사")), None)
        mats = [c for c, v in row.items() if _is_material_header(v)]
        if maker is not None and mats:
            return i, maker, mats
    return None


def from_workbook(book: dict[str, Rows], ids: dict[str, str]) -> list[Customer]:
    """ids: 고객사 이름 → 가명 ID (드라이브 키워드 표·JSON에서). 없으면 이름 해시로 만든다."""
    from app.b1_select.match.drive_customers import pseudo_id
    from app.b1_select.match.persona import describe

    out: dict[str, Customer] = {}
    products: dict[str, list[str]] = {}
    origins = maker_origins(book)
    for tab, rows in book.items():
        name = customer_name(tab)
        head = _header(rows) if name else None
        if not (name and head):
            continue
        start, maker_col, mat_cols = head
        cid = ids.get(name) or pseudo_id(name)
        c = out.setdefault(cid, Customer(customer_id=cid, display_name=name))
        prod_col = next((k for k, v in rows[start].items() if v in PRODUCT_HEADERS), None)
        for row in rows[start + 1 :]:
            if prod_col is not None and row.get(prod_col, "").strip():
                products.setdefault(cid, []).append(row[prod_col].strip())
            maker = maker_name(row.get(maker_col, "")) if maker_col is not None else ""
            if maker and maker not in c.makers:
                c.makers.append(maker)
            countries: list[str | None] = list(origins.get(name, {}).get(maker, [])) or [None]
            for col in mat_cols:
                for mat in materials(row.get(col, "")):
                    for country in countries:
                        kw = Keyword(origin_country=country, food_type=mat)
                        if kw not in c.keywords:
                            c.keywords.append(kw)
    for cid, c in out.items():
        c.persona = describe(c, products.get(cid))
    return list(out.values())
