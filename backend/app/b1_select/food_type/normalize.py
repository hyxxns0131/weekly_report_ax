"""B1-10 식품유형 표기 정규화 (목업: config/b1/food_types.json의 aliases)."""

import json
import re
from functools import lru_cache
from typing import Any

from app.core.config import REPO_ROOT

CONFIG = REPO_ROOT / "backend" / "config" / "b1" / "food_types.json"


@lru_cache
def _config() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(CONFIG.read_text(encoding="utf-8"))
    return data


# 정보마루 부적합 목록은 농·임·수산물을 식품원료목록 형식 "원료명(부위,상태)"로 쓴다
# (예: 커피원두(씨앗,건조)). 고객사 이력은 "커피원두"만 쓰므로 이 괄호를 떼고 비교한다.
# 괄호 안이 모두 아래 단어일 때만 뗀다: 카레(커리)분, 금속제(불소수지도장)처럼 이름의 일부인
# 괄호는 그대로 둔다.
PART_STATE_WORDS = frozenset(
    {
        # 부위
        "씨앗", "종자", "열매", "과실", "과육", "과피", "껍질", "잎", "어린잎", "줄기", "꽃",
        "꽃봉오리", "뿌리", "덩이뿌리", "뿌리줄기", "근경", "알뿌리", "비늘줄기", "덩이줄기",
        "자실체", "균사체", "전초", "지상부", "순", "싹", "가지", "수피", "목부", "수지",
        "살", "육", "알", "내장", "뼈", "지느러미", "껍데기",
        # 상태
        "건조", "냉동", "냉장", "신선", "염장", "분말", "가열", "자숙", "훈제", "탈각", "절단",
        "생물", "활", "선어",
    }
)  # fmt: skip
PART_STATE = re.compile(r"^(.+?)\s*\(([^()]+)\)$")


def strip_part_state(value: str) -> str:
    """ "커피원두(씨앗,건조)" → "커피원두". 괄호 안이 부위·상태 단어가 아니면 그대로."""
    m = PART_STATE.match(value)
    if not m:
        return value
    parts = [p.strip() for p in re.split(r"[,·/]", m.group(2)) if p.strip()]
    if parts and all(p in PART_STATE_WORDS for p in parts):
        return m.group(1).strip()
    return value


# 가운뎃점 표기 차이 (12-07): 식품공전은 "과·채주스", 정보마루·I2510 분류표는 "과.채주스",
# 담당자는 "과채주스"로도 쓴다. 점·띄어쓰기를 뺀 글자가 같으면 분류표 이름으로 맞춘다.
DOTS = re.compile(r"[·ㆍ・.\s]")


def dot_key(value: str) -> str:
    return DOTS.sub("", value)


@lru_cache
def _by_dot_key() -> dict[str, str]:
    """점·띄어쓰기를 뺀 글자 → 분류표(I2510)·설정에 있는 이름.

    둘 이상이 겹치는 글자는 넣지 않는다.
    """
    from app.b1_select.food_type.hierarchy import known_names  # 서로 import하므로 여기서

    cfg = _config()
    names = known_names() | set(cfg.get("words", [])) | set(cfg.get("aliases", {}).values())
    found: dict[str, set[str]] = {}
    for name in names:
        found.setdefault(dot_key(name), set()).add(name)
    return {k: next(iter(v)) for k, v in found.items() if len(v) == 1}


def normalize_food_type(raw: str | None) -> str | None:
    if not raw:
        return None
    value = raw.strip()
    aliases: dict[str, str] = _config().get("aliases", {})
    if value in aliases:
        return aliases[value]
    base = strip_part_state(value)
    out = aliases.get(base, base)
    return _by_dot_key().get(dot_key(out), out)


def find_food_types(text: str | None) -> list[str]:
    """본문에 나온 식품유형 단어(표준 이름)를 순서대로. 법령·정책 항목의 고객사 후보용.

    찾는 단어는 food_types.json의 words·aliases. 긴 단어부터 보고 찾은 자리는 지워서
    "쌀과자"가 "과자"로 한 번만 잡히게 한다.
    """
    if not text:
        return []
    cfg = _config()
    aliases: dict[str, str] = cfg.get("aliases", {})
    terms = set(cfg.get("words", [])) | set(aliases) | set(aliases.values())
    found: list[tuple[int, str]] = []
    rest = text
    for term in sorted(terms, key=len, reverse=True):
        pos = rest.find(term)
        while pos != -1:
            found.append((pos, aliases.get(term, term)))
            rest = rest[:pos] + " " * len(term) + rest[pos + len(term) :]
            pos = rest.find(term)
    out: list[str] = []
    for _, name in sorted(found):
        if name not in out:
            out.append(name)
    return out
