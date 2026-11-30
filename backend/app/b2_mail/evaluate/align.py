"""B2-06 항목 맞추기: 정답 항목과 이번 결과 항목을 같은 항목끼리 짝짓는다.

기준 (config/b2/eval.json):
1. 종류(부적합·검사지시 등)가 같아야 한다.
2. 원산지가 둘 다 있는데 서로 다르면 다른 항목이다.
3. 제조사가 같으면 같은 항목(가장 강함). 아니면 제품명이 비슷해야 한다
   (띄어쓰기·대소문자·[가상] 같은 꼬리표·회사 꼬리말을 지운 뒤, 한쪽이 다른 쪽에 들어 있거나
   difflib 비슷한 정도가 product_similarity 이상).
4. 한 항목은 한 번만 짝짓는다. 점수가 높은 짝부터 정한다.
"""

import json
import re
from difflib import SequenceMatcher
from functools import cache
from typing import Any

from app.b2_mail.evaluate.golden import GoldenItem
from app.b2_mail.report.section1_unfit import category_of
from app.core.config import REPO_ROOT
from app.core.schema import SelectedItem

CONFIG = REPO_ROOT / "backend" / "config" / "b2" / "eval.json"


@cache
def config() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(CONFIG.read_text(encoding="utf-8"))
    return data


def norm(s: str | None, company: bool = False) -> str:
    """비교용 글자: [꼬리표]·띄어쓰기·기호를 지운다. company=True면 회사 꼬리말도 지운다."""
    if not s:
        return ""
    t = re.sub(r"\[[^\]]*\]", " ", s.lower())
    if company:
        for suffix in sorted(config()["company_suffixes"], key=len, reverse=True):
            t = t.replace(suffix, " ")
    return re.sub(r"[\W_]+", "", t)


def country_key(c: str | None) -> str:
    n = norm(c)
    for name, aliases in config()["country_aliases"].items():
        if n == norm(name) or n in {norm(a) for a in aliases}:
            return norm(name)
    return n


def same_country(a: str | None, b: str | None) -> bool:
    return bool(country_key(a)) and country_key(a) == country_key(b)


def similar(a: str | None, b: str | None) -> float:
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    if na in nb or nb in na:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def same_maker(a: str | None, b: str | None) -> bool:
    na, nb = norm(a, company=True), norm(b, company=True)
    if len(na) < 3 or len(nb) < 3:
        return False
    return na == nb or na in nb or nb in na


def text_of(i: SelectedItem) -> str:
    """사람이 읽는 항목 이름 (누락·과다 목록에 쓴다)."""
    e = i.extracted
    return (e.product_name_ko if e else None) or i.raw.title


def score(g: GoldenItem, i: SelectedItem) -> float | None:
    """같은 항목이면 점수(클수록 확실), 아니면 None."""
    if category_of(i) != g.category:
        return None
    e = i.extracted
    origin = e.origin_country if e else None
    if g.country and origin and not same_country(g.country, origin):
        return None
    names = [i.raw.title] + ([e.product_name_ko, e.product_name_en] if e else [])
    prod = max(similar(g.product, n) for n in names)
    if same_maker(g.maker, e.maker if e else None):
        return 2.0 + prod
    if prod >= config()["product_similarity"]:
        return prod
    return None


def align(golden: list[GoldenItem], items: list[SelectedItem]) -> dict[str, SelectedItem | None]:
    """정답 ref → 짝지은 이번 항목(없으면 None)."""
    pairs: list[tuple[float, int, int]] = []
    for gi, g in enumerate(golden):
        for ii, i in enumerate(items):
            s = score(g, i)
            if s is not None:
                pairs.append((s, gi, ii))
    result: dict[str, SelectedItem | None] = {g.ref: None for g in golden}
    used: set[int] = set()
    for _, gi, ii in sorted(pairs, key=lambda p: -p[0]):
        ref = golden[gi].ref
        if result[ref] is None and ii not in used:
            result[ref] = items[ii]
            used.add(ii)
    return result
