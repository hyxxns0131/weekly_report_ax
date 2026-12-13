"""B1-11 검역 이력(엑셀) → 용기 고객사의 제조사·재질 키워드.

- 탭 1개 = 고객사 1곳의 신고 건 또는 정밀검사 실적. 탭 이름에서 " 실적", " 실적DB" 등을 떼면
  고객사 이름이 된다. "백업" 탭과 제조사·재질 칸이 없는 탭(안내 탭 등)은 건너뛴다.
- 제조사 칸: "회사명 (해외제조업소 코드)" → 회사명만. 같은 제조사 규칙(1번)에 쓴다.
- 재질 칸: 신고용 재질 코드명(예: 금속제(불소수지도장))을 공전 재질 이름으로 바꾼다.
  도장·코팅·도금은 바탕 재질과 식품 접촉면 재질을 둘 다 키워드로 둔다
  (금속제(불소수지도장) → 금속제, 불소수지. 공전 Ⅴ.5 금속제 정의: 접촉면 재질 규격 적용).
- 원산지: 검역 이력에서는 정하지 않는다(None = 전 국가).
  12-09 기업 미팅: 원산지가 중국·태국이어도 달러로 결제하는 경우가 많아 결제 통화(CI 통화)로
  원산지를 추정하면 틀린다 → 통화 추정을 뺐다. 원산지 조건이 필요하면 담당자가
  보고서용 고객사 등록에서 원산지를 직접 넣는다.
고객사 이름은 이 PC에서만 쓴다. 저장소·Supabase·LLM으로 보내지 않는다.
"""

import re

from app.b1_select.food_type.normalize import normalize_food_type
from app.b1_select.match.customers import Customer, Keyword
from app.b1_select.match.xlsx_reader import Rows

TAB_SUFFIX = re.compile(r"\s*(실적\s*DB|실적)$")
SKIP_TAB = ("백업",)
MAKER_CODE = re.compile(r"\s*\([A-Z]{2}\d{6,}\)\s*$")
SPEC_NOTE = re.compile(r"\[.*?\]")
SURFACE = re.compile(r"^(.+?)\s*(도장|코팅|도금)$")
INNER_MATERIALS = {"알루미늄", "스테인레스"}  # 괄호 안에 와도 재질로 보는 이름
HEADER_ROWS = 15
PRODUCT_HEADERS = ("제품명", "모델")  # 페르소나용 대표 제품 (match/persona.py)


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
            for col in mat_cols:
                for mat in materials(row.get(col, "")):
                    kw = Keyword(origin_country=None, food_type=mat)  # 원산지는 정하지 않는다
                    if kw not in c.keywords:
                        c.keywords.append(kw)
    for cid, c in out.items():
        c.persona = describe(c, products.get(cid))
    return list(out.values())
