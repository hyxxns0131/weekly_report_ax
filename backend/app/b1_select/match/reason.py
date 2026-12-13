"""B1-11 근거 문장 만들기 (RULES.md 11-2, 기존 도구 import_failures.related 형식).

근거는 한 줄로 짧게 쓴다. 화면의 ? 말풍선 안에 그대로 보인다.
"""

import re

from app.b1_select.food_type.hierarchy import is_material

SAME_MAKER_NOTE = "같은 제조사 → 강조, 별도 안내"


def kind(word: str) -> str:
    """고무제·폴리프로필렌 같은 기구·용기 재질은 "재질", 그 밖은 "식품유형" (12-04 사용자 요청)."""
    return "재질" if is_material(word) else "식품유형"


def maker_reason(maker: str, customer: str) -> str:
    return f"같은 제조사({maker}) 수입 이력 ({customer}) · {SAME_MAKER_NOTE}"


def hs_reason(hs: str, customer: str) -> str:
    return f"HS 코드 {hs} 일치 ({customer}) · HS 기준 연도 확인 필요"


def origin_food_type_reason(country: str | None, food_type: str, customer: str) -> str:
    """country=None: 고객사 키워드에 원산지가 없음(전 국가) → 원산지 일치라고 쓰지 않는다."""
    if country is None:
        return f"{kind(food_type)} '{food_type}' 일치 ({customer} 키워드 · 원산지 구분 없음)"
    return f"원산지 '{country}' + {kind(food_type)} '{food_type}' 일치 ({customer} 키워드)"


UNKNOWN_NOTE = "식품유형 표에 없는 품목(글자 그대로 일치)"


def product_under_reason(food_type: str, product: str, customer: str) -> str:
    return f"식품유형 '{food_type}'은 품목 '{product}'에 속함 ({customer})"


def product_group_reason(food_type: str, group: str, subs: str, customer: str) -> str:
    return (
        f"식품유형 '{food_type}', 상위 품목 '{group}'만 일치 "
        f"({customer} 품목: {group}({subs})) · 검토 필요"
    )


def parent_reason(
    country: str | None, parent: str, food_type: str, keyword: str, customer: str
) -> str:
    """country=None: 고객사 키워드에 원산지가 없음(전 국가). 화면이 ↔ 앞뒤 값을 칩으로 보여 준다."""
    origin = f"원산지 '{country}' 일치, " if country else ""
    tail = "" if country else " · 원산지 구분 없음"
    return (
        f"{origin}상위 분류 '{parent}'만 일치: 항목 '{food_type}' ↔ {customer} '{keyword}'"
        f"{tail} · 검토 필요"
    )


ORIGIN_DIFF = "검토 필요: 원산지 다름"


def food_type_only_reason(food_type: str, customer: str, origin_known: bool = True) -> str:
    origin = "원산지 다름" if origin_known else "원산지 정보 없음"
    return f"{kind(food_type)} '{food_type}'만 일치({origin}) ({customer}) · 검토 필요"


def origin_diff_reason(food_type: str, country: str, theirs: list[str], customer: str) -> str:
    """식품유형(재질)은 같고 원산지만 다름 (12-02 미팅).
    화면은 첫 따옴표를 식품유형·재질로 읽는다."""
    their = ", ".join(theirs)
    head = f"{kind(food_type)} '{food_type}' 일치"
    return f"{head} · {ORIGIN_DIFF}: 항목 '{country}' ↔ {customer} '{their}'"


def keyword_reason(word: str, where: str, customer: str) -> str:
    """담당자가 더한 키워드 (rules/keyword.py). 화면은 '담당자 키워드'로 시작하는지로 구분한다."""
    return f"담당자 키워드 '{word}' 일치 ({where} · {customer}) · 검토 필요"


def body_food_type_reason(food_type: str, customer: str) -> str:
    return f"본문에 '{food_type}' 언급 ({customer}) · 검토 필요"


def body_parent_reason(parent: str, keyword: str, customer: str) -> str:
    """본문의 상위 유형이 고객사 키워드를 품는다 (12-09, 예: 당류 ⊃ 물엿)."""
    return f"본문에 상위 유형 '{parent}' 언급, '{keyword}' 포함 ({customer}) · 검토 필요"


def words_in(text: str) -> list[str]:
    """근거 문장에 든 단어: 따옴표 안 값, 제조사 괄호 안 이름, HS 코드 (화면 'A사(키워드)'용)."""
    out = re.findall(r"'([^']+)'", text)
    maker = re.match(r"같은 제조사\((.+?)\) 수입 이력", text)
    hs = re.match(r"HS 코드 (\S+)", text)
    return [*out, *(m.group(1) for m in (maker, hs) if m)]
