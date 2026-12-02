"""B1-11 고객사 페르소나 한 줄 (화면 표시용): "(전기밥솥·에어프라이어) 용기 회사".

- 용기 고객사(키워드가 대부분 재질): 검역 이력 제품명에서 자주 나온 제품 2개. 제품명이 없으면 재질.
- 식품 고객사: 식품유형 키워드 2개. 상위 유형이 절반 이상 같으면 그 이름(예: 주류 회사).
- 실행할 때 고객사 자료에서 만든다. 저장소·Supabase·LLM으로 보내지 않는다(고객사 힌트가 될 수 있음).
"""

import re
from collections import Counter

from app.b1_select.food_type.hierarchy import parent_of
from app.b1_select.match.customers import Customer, Keyword

TOP = 2
MATERIAL_WORDS = ("스테인레스", "알루미늄", "법랑", "고무")
# 영문 제품명 단어 → 한국어 (검역 이력 제품명에 자주 나오는 것만)
PRODUCT_EN = {
    "COOKWARE": "조리기구",
    "POT": "냄비",
    "PAN": "프라이팬",
    "WOK": "웍",
    "LID": "뚜껑",
    "SPATULA": "뒤집개",
    "SPATULAS": "뒤집개",
    "TRAY": "쟁반",
    "KETTLE": "주전자",
    "CUP": "컵",
    "MUG": "머그컵",
    "PLATE": "접시",
    "BOWL": "그릇",
    "BOTTLE": "병",
    "TUMBLER": "텀블러",
    "KNIFE": "칼",
    "STONEWARE": "도자기 식기",
}
STOP = {"가상", "제품명", "없음", "부분품", "부속품", "미만", "이상", "용", "세트"}
KO_WORD = re.compile(r"[가-힣]{2,}")
EN_WORD = re.compile(r"[A-Za-z]{2,}")


def is_material(word: str) -> bool:
    return (
        word.endswith("제")
        or "수지" in word
        or word.startswith("폴리")
        or any(word.startswith(m) for m in MATERIAL_WORDS)
    )


def product_words(names: list[str]) -> list[str]:
    """제품명 목록 → 자주 나온 제품 이름 (괄호 안 모델명·숫자 단위는 뺀다)."""
    count: Counter[str] = Counter()
    for name in names:
        text = re.sub(r"\(.*?\)", " ", name)
        words = [w for w in KO_WORD.findall(text) if w not in STOP]
        words += [PRODUCT_EN[w] for w in EN_WORD.findall(text.upper()) if w in PRODUCT_EN]
        count.update(dict.fromkeys(words, 1))  # 한 제품명 안 같은 단어는 1번만
    return [w for w, _ in count.most_common(TOP)]


def describe(c: Customer, product_names: list[str] | None = None) -> str:
    first: dict[str, Keyword] = {}
    for k in c.keywords:
        first.setdefault(k.food_type, k)
    foods = list(first)
    if not foods:
        return ""
    if sum(is_material(f) for f in foods) * 2 >= len(foods):
        items = product_words(product_names or []) or foods[:TOP]
        return f"({'·'.join(items)}) 용기 회사"
    groups = Counter(g for f, k in first.items() if (g := k.group or parent_of(f)))
    group, n = groups.most_common(1)[0] if groups else ("", 0)
    kind = f"{group} 회사" if n >= 2 and n * 2 >= len(foods) else "식품 회사"
    return f"({'·'.join(foods[:TOP])}) {kind}"
