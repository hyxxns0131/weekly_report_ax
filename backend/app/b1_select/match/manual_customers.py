"""B1-11·B1-15 설정 화면에서 입력한 화주 + 품목 (2026-12 기업 피드백).

검역 이력을 받을 업체가 많아, 담당자가 "화주"와 "품목"만 입력해도 매칭되게 한다.
- 품목 형식: "상위(하위, 하위)" 또는 단어 하나. 여러 품목은 줄바꿈·";"·괄호 밖 ","로 나눈다.
  예) "주류(과실주, 위스키)" → 하위 유형 과실주·위스키 (상위 품목 주류)
- 하위 유형은 키워드(원산지 없음 = 전 국가)가 되고, 상위 품목은 Keyword.group에 둔다.
- 계약 고객사(드라이브·샘플)를 고르면 base_id에 그 ID를 두고, 품목을 그 고객사 키워드에 덧붙인다
  (customers.load_customers). 고객사 카드가 따로 생기지 않는다. 고르지 않으면 새 화주.
- 화주 이름은 실명이라 data/(커밋 안 함) 로컬 파일에만 둔다. ID는 가명(M001…).
  Supabase·GitHub·LLM으로 보내지 않는다 (AGENTS.md 0-3).
"""

import json
import re
from pathlib import Path

from pydantic import BaseModel

from app.b1_select.food_type.normalize import normalize_food_type
from app.b1_select.match.customers import Customer, Keyword
from app.core.config import get_settings

FILE_NAME = "b1_customers_manual.json"
ID_PREFIX = "M"


class ManualCustomer(BaseModel):
    customer_id: str
    display_name: str
    products: str
    base_id: str | None = None


class ManualInput(BaseModel):
    display_name: str
    products: str
    base_id: str | None = None  # 계약 고객사 ID (없으면 새 화주)


class ManualError(ValueError):
    pass


def store_path() -> Path:
    return get_settings().data_dir / FILE_NAME


def _split_top(text: str) -> list[str]:
    """괄호 밖의 줄바꿈·;·, 로 나눈다."""
    parts: list[str] = []
    depth, cur = 0, ""
    for ch in text:
        if ch in "(（":
            depth += 1
        elif ch in ")）":
            depth = max(depth - 1, 0)
        if depth == 0 and ch in "\n;,":
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p.strip() for p in parts if p.strip()]


def parse_products(text: str) -> list[Keyword]:
    out: list[Keyword] = []
    for part in _split_top(text):
        m = re.fullmatch(r"(.+?)\s*[(（](.*)[)）]", part)
        group = normalize_food_type(m.group(1)) if m else None
        subs = [s for s in re.split(r"[,、/]", m.group(2)) if s.strip()] if m else [part]
        if m and not subs:  # "주류()"처럼 하위가 비면 상위 자체를 품목으로
            subs, group = [m.group(1)], None
        for s in subs:
            food = normalize_food_type(s)
            if food and all(k.food_type != food for k in out):
                out.append(Keyword(food_type=food, group=group))
    return out


def _read() -> list[ManualCustomer]:
    p = store_path()
    if not p.exists():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    return [ManualCustomer.model_validate(r) for r in data.get("customers", [])]


def _write(rows: list[ManualCustomer]) -> None:
    p = store_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    body = {"customers": [r.model_dump() for r in rows]}
    p.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _to_customer(r: ManualCustomer) -> Customer:
    return Customer(
        customer_id=r.customer_id,
        display_name=r.display_name,
        keywords=parse_products(r.products),
        manual=True,
        products=r.products,
        base_id=r.base_id,
    )


def load() -> list[Customer]:
    return [_to_customer(r) for r in _read()]


def _check(body: ManualInput) -> ManualInput:
    name, products = body.display_name.strip(), body.products.strip()
    if not name:
        raise ManualError("화주 이름을 입력해 주세요.")
    if not parse_products(products):
        raise ManualError("품목을 입력해 주세요. 예) 주류(과실주, 위스키) 또는 냉동새우")
    return ManualInput(display_name=name, products=products, base_id=body.base_id or None)


def add(body: ManualInput) -> Customer:
    body = _check(body)
    rows = _read()
    used = [int(r.customer_id[1:]) for r in rows if r.customer_id[1:].isdigit()]
    row = ManualCustomer(
        customer_id=f"{ID_PREFIX}{max(used, default=0) + 1:03d}", **body.model_dump()
    )
    _write([*rows, row])
    return _to_customer(row)


def update(customer_id: str, body: ManualInput) -> Customer:
    body = _check(body)
    rows = _read()
    for i, r in enumerate(rows):
        if r.customer_id == customer_id:
            rows[i] = ManualCustomer(customer_id=customer_id, **body.model_dump())
            _write(rows)
            return _to_customer(rows[i])
    raise KeyError(customer_id)


def delete(customer_id: str) -> None:
    rows = _read()
    left = [r for r in rows if r.customer_id != customer_id]
    if len(left) == len(rows):
        raise KeyError(customer_id)
    _write(left)
