"""B1-10 식품유형·기구 재질 상하위.

- 기본: config/b1/i2510_types.json (식품안전나라 I2510 품목유형코드, i2510.py로 받음).
  같은 이름이 여러 곳에 있으면(예: 위스키 → 주류 / 증류주류) 모든 위치의 상위를 후보로 본다.
- 너무 넓은 분류(1·2단계: 식물성, 가공식품, 수산물, 합성수지제 등)와 "기타…"는 상위로 쓰지 않는다.
- 데모 표(config/b1/food_types.json의 parents)는 그대로 먼저 본다.
"""

import json
from collections import defaultdict
from functools import lru_cache

from app.b1_select.food_type.normalize import _config
from app.core.config import REPO_ROOT

I2510_FILE = REPO_ROOT / "backend" / "config" / "b1" / "i2510_types.json"
MIN_LEVEL = 3  # 이 단계 이상만 상위 분류로 쓴다
DEMO_LEVEL = 99  # 데모 표의 상위는 가장 구체적인 것으로 본다


@lru_cache
def _types() -> dict[str, list[str]]:
    """코드 → [이름, 상위 코드, 단계]. 파일이 없으면 빈 표(데모 표만 쓴다)."""
    if not I2510_FILE.exists():
        return {}
    data: dict[str, dict[str, list[str]]] = json.loads(I2510_FILE.read_text(encoding="utf-8"))
    return data.get("types", {})


@lru_cache
def _codes_by_name() -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for code, (name, _parent, _lv) in _types().items():
        out[name].append(code)
    return dict(out)


def _usable(name: str, level: int) -> bool:
    return level >= MIN_LEVEL and not name.startswith("기타")


@lru_cache
def ancestors(food_type: str | None) -> dict[str, int]:
    """상위 분류 이름 → 단계(클수록 구체적). 자기 자신은 넣지 않는다."""
    if not food_type:
        return {}
    types = _types()
    out: dict[str, int] = {}
    demo: dict[str, str] = _config().get("parents", {})
    if food_type in demo:
        out[demo[food_type]] = DEMO_LEVEL
    for code in _codes_by_name().get(food_type, []):
        parent = types[code][1]
        while parent in types:
            name, up, lv = types[parent]
            level = int(lv) if lv.isdigit() else 0
            if _usable(name, level):
                out[name] = max(out.get(name, 0), level)
            parent = up
    out.pop(food_type, None)
    return out


@lru_cache
def known_names() -> frozenset[str]:
    """식품유형 표(food_types.json, I2510 품목유형)에 있는 이름 전부."""
    cfg = _config()
    aliases: dict[str, str] = cfg.get("aliases", {})
    parents: dict[str, str] = cfg.get("parents", {})
    names = set(cfg.get("words", [])) | set(aliases.values()) | set(parents) | set(parents.values())
    return frozenset(names | set(_codes_by_name()))


def is_known(food_type: str) -> bool:
    """식품유형 표(food_types.json, I2510 품목유형)에 있는 이름인지."""
    return food_type in known_names()


MATERIAL_ROOT = "F0000000000000"  # I2510 1단계 "기구 및 용기포장"
# I2510 표에 이름이 없는 재질 (검역 이력 표기).
# "…제"로 끝나는 식품(효소제 등)이 있어 끝 글자로는 보지 않는다.
MATERIAL_WORDS = ("스테인레스", "알루미늄", "법랑", "실리콘", "도자기")


def _root(code: str) -> str:
    types = _types()
    while types[code][1] in types:
        code = types[code][1]
    return code


@lru_cache
def is_material(word: str | None) -> bool:
    """기구·용기 재질 이름인지 (식품유형이 아니라).
    근거 문장에서 "재질"/"식품유형"을 고를 때 쓴다 (12-04)."""
    if not word:
        return False
    codes = _codes_by_name().get(word)
    if codes:
        return any(_root(c) == MATERIAL_ROOT for c in codes)
    return "수지" in word or word.startswith("폴리") or word.startswith(MATERIAL_WORDS)


def parent_of(food_type: str | None) -> str | None:
    """가장 구체적인 상위 분류 하나. 없으면 None."""
    found = ancestors(food_type)
    return max(found, key=lambda n: found[n]) if found else None


def common_group(a: str | None, b: str | None) -> str | None:
    """두 유형이 같은 묶음이면 그 묶음 이름(가장 구체적인 것), 아니면 None.

    - 한쪽이 다른 쪽의 상위면 그 상위 (예: 상어냉동 ↔ 상어 → 상어)
    - 같은 상위를 공유하면 그 상위 (예: 위스키 ↔ 과실주 → 주류)
    같은 이름이면 None (그건 3번 규칙 "식품유형 일치"가 본다).
    """
    if not (a and b) or a == b:
        return None
    up_a, up_b = ancestors(a), ancestors(b)
    if b in up_a:
        return b
    if a in up_b:
        return a
    shared = set(up_a) & set(up_b)
    if not shared:
        return None
    return max(shared, key=lambda n: min(up_a[n], up_b[n]))
