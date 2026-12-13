"""B1-13 LawChange 만들기·요약.

법령명·번호·날짜·조항은 API 원문에서만 채우고 없으면 None("확인 필요").
요지는 지금 LLM 없이 제개정 이유 원문을 발췌한다(LLM 요약은 core/llm.py 준비 후).
related_food_types는 법령명·조문·제개정 이유에 나온 식품유형 단어(food_type/normalize.py).
"""

import re
from datetime import date
from typing import Any

from app.b1_select.food_type.normalize import find_food_types
from app.core.schema import Crosscheck, LawChange

# 사람이 여는 원문 링크는 국가법령정보센터 공개 화면으로 둔다 (12-07).
# DRF/lawService.do는 OPEN API라 OC 없이 브라우저로 열면 "사용자 인증에 실패"가 뜨고,
# OC를 붙이면 우리 API 아이디가 메일·화면에 노출된다.
DETAIL_URL = "https://www.law.go.kr/LSW/admRulInfoP.do?admRulSeq={serial}"
LAW_URL = "https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq={mst}"


def _date(v: Any) -> date | None:
    s = str(v or "").strip().replace("-", "").replace(".", "")
    if len(s) != 8 or not s.isdigit():
        return None
    return date(int(s[:4]), int(s[4:6]), int(s[6:]))


def _lines(v: Any) -> list[str]:
    """법제처 본문 칸은 문자열·목록·목록 안의 목록·사전으로 온다. 줄 목록으로 편다.

    예: 제개정이유 = {"제개정이유내용": [["◇ 제ㆍ개정 이유", "…"]]}
    """
    if v is None:
        return []
    if isinstance(v, dict):
        return [line for x in v.values() for line in _lines(x)]
    if isinstance(v, list):
        return [line for x in v for line in _lines(x)]
    return [str(v)]


def _is_heading(line: str) -> bool:
    """ "[일부개정]", "◇ 개정이유 및 주요내용" 같은 머리줄."""
    s = line.strip()
    return (s.startswith("[") and s.endswith("]")) or (s.startswith("◇") and len(s) <= 20)


def _text(v: Any) -> str | None:
    t = "\n".join(_lines(v)).strip()
    return t or None


def from_admrul(row: dict[str, Any], detail: dict[str, Any] | None) -> LawChange:
    serial = str(row.get("행정규칙일련번호") or row.get("행정규칙ID") or "")
    info = (detail or {}).get("행정규칙기본정보", {})
    reason = _text((detail or {}).get("제개정이유내용") or (detail or {}).get("제개정이유"))
    articles = _text((detail or {}).get("조문내용"))
    link = _text(row.get("행정규칙상세링크"))
    name = _text(row.get("행정규칙명") or info.get("행정규칙명"))
    return LawChange(
        id=f"law:{serial}",
        law_name=name,
        kind="행정규칙",
        change_type=_text(row.get("제개정구분명") or info.get("제개정구분명")),
        number=_text(row.get("발령번호") or info.get("발령번호")),
        promulgated_at=_date(row.get("발령일자") or info.get("발령일자")),
        effective_at=_date(row.get("시행일자") or info.get("시행일자")),
        articles=articles[:2000] if articles else None,
        ai_summary=summarize(reason),
        source_url=_url(link, serial),
        crosscheck=Crosscheck.not_checked,
        related_food_types=find_food_types(" ".join(t for t in (name, articles, reason) if t)),
    )


def from_law(row: dict[str, Any], detail: dict[str, Any] | None) -> LawChange:
    """법령(법률·시행령·시행규칙) 검색 1행 + 본문 → LawChange.

    검색 결과의 법령상세링크에는 우리 OC(API 아이디)가 들어 있어 저장하지 않고,
    OC 없는 국가법령정보센터 공개 주소를 만든다.
    시행일은 검색 행 값을 먼저 쓴다(본문 기본정보 시행일은 별표별 시행일과 다를 수 있음).
    """
    d = detail or {}
    mst = str(row.get("법령일련번호") or "")
    info = d.get("기본정보", {})
    reason = _text((d.get("제개정이유") or {}).get("제개정이유내용"))
    articles = _text((d.get("개정문") or {}).get("개정문내용"))
    name = _text(row.get("법령명한글") or info.get("법령명_한글"))
    law_kind = _text(row.get("법령구분명"))
    return LawChange(
        id=f"law:ls{mst}",
        law_name=name,
        kind=f"법령({law_kind})" if law_kind else "법령",
        change_type=_text(row.get("제개정구분명") or info.get("제개정구분")),
        number=_text(row.get("공포번호") or info.get("공포번호")),
        promulgated_at=_date(row.get("공포일자") or info.get("공포일자")),
        effective_at=_date(row.get("시행일자") or info.get("시행일자")),
        articles=articles[:2000] if articles else None,
        ai_summary=summarize(reason),
        source_url=LAW_URL.format(mst=mst) if mst else None,
        crosscheck=Crosscheck.not_checked,
        related_food_types=find_food_types(" ".join(t for t in (name, articles, reason) if t)),
    )


def _url(link: str | None, serial: str) -> str | None:
    """절대 링크가 있으면 그것을, 없으면 일련번호로 만든 공개 화면 링크.

    OPEN API 주소(/DRF/, OC 포함)는 브라우저로 못 열고 OC가 노출되므로 링크로 쓰지 않는다.
    """
    if link and link.startswith("http") and "/DRF/" not in link:
        return link
    return DETAIL_URL.format(serial=serial) if serial else None


def from_public_row(r: dict[str, Any]) -> LawChange:
    """Supabase pub_law_change 행 → LawChange."""
    return LawChange(
        id=str(r["id"]),
        law_name=r.get("law_name"),
        kind=r.get("kind"),
        change_type=r.get("change_type"),
        number=r.get("number"),
        promulgated_at=_date(r.get("promulgated_at")),
        effective_at=_date(r.get("effective_at")),
        articles=r.get("articles"),
        ai_summary=summarize(r.get("reason_text")),
        source_url=r.get("url"),
        related_food_types=find_food_types(
            " ".join(str(r.get(k) or "") for k in ("law_name", "articles", "reason_text"))
        ),
    )


EXCERPT_LEN = 300
EXCERPT_MARK = "… (원문 발췌)"
# 문장 끝: "~다." "~임." "~함." "~음." 또는 두 글자 이상 한글 뒤 마침표.
# "가." "나." 같은 목록 번호는 문장 끝으로 보지 않는다.
SENTENCE_END = re.compile(r"(?:[다임함음]\.|(?<=[가-힣]{2})[.。])(?=\s|$)")
PAIRS = {"(": ")", "[": "]", "「": "」", "『": "』", "<": ">", "（": "）"}


def drop_open_fragment(text: str) -> str:
    """잘린 끝에 남은 닫히지 않은 괄호 조각을 뗀다. 예: "… 개정 [안 제2. 3. 5) (3)" → "… 개정"."""
    stack: list[int] = []
    for i, ch in enumerate(text):
        if ch in PAIRS:
            stack.append(i)
        elif stack and ch == PAIRS[text[stack[-1]]]:
            stack.pop()
    return text[: stack[0]].rstrip(" ,·ㆍ") if stack else text


def cut_excerpt(text: str, limit: int = EXCERPT_LEN) -> str:
    """limit자 안에서 문장 끝에서 자르고, 닫히지 않은 괄호 조각은 뺀다 (12-03 KHW 피드백)."""
    if len(text) <= limit:
        return text
    return _trim(text[:limit]) + EXCERPT_MARK


def _trim(head: str) -> str:
    """잘린 글을 마지막 문장 끝(앞 1/3보다 뒤), 없으면 마지막 띄어쓰기에서 끊고 괄호 조각을 뗀다."""
    ends = list(SENTENCE_END.finditer(head))
    if ends and ends[-1].end() >= len(head) // 3:
        head = head[: ends[-1].end()]
    elif " " in head:
        head = head.rsplit(" ", 1)[0]
    return drop_open_fragment(head).rstrip()


def tidy_excerpt(text: str | None) -> str | None:
    """이미 저장된 발췌(예전: 300자에서 그냥 자름)의 끝 조각을 정리한다. 잘리지 않은 글은 그대로."""
    if not text or not text.endswith(EXCERPT_MARK):
        return text
    return _trim(text[: -len(EXCERPT_MARK)].rstrip()) + EXCERPT_MARK


def summarize(reason: str | None) -> str | None:
    """LLM 연결 전: 원문 발췌(앞 300자 안, 문장 단위). 원문이 없으면 None → "확인 필요"."""
    if not reason:
        return None
    body = "\n".join(line for line in reason.splitlines() if not _is_heading(line))
    text = " ".join((body or reason).split())
    return cut_excerpt(text)
