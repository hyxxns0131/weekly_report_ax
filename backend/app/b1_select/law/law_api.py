"""B1-12 법제처 국가법령정보 OPEN API (기존 도구 law_api.py의 search_admrul·admrul_detail 방식).

- OC(LAW_API_OC)와 등록한 공인 IP에서만 동작한다. 검증 실패면 LawApiError로 이유를 알린다.
- 응답 칸 이름은 법제처 JSON 기준. 없는 칸은 None으로 두고 화면에 "확인 필요"로 보인다.
"""

import time
from datetime import date
from typing import Any

import httpx

from app.core.config import get_settings

BASE = "https://www.law.go.kr/DRF"
TIMEOUT = 20.0
PAGE_SIZE = 100  # 법제처 검색 한 쪽 최대 건수
MAX_PAGES = 5


class LawApiError(Exception):
    pass


def _get(path: str, params: dict[str, str]) -> dict[str, Any]:
    s = get_settings()
    if not s.law_api_oc:
        raise LawApiError(".env에 LAW_API_OC(법제처 OPEN API 아이디)를 넣어 주세요.")
    try:
        res = httpx.get(
            f"{BASE}/{path}",
            params={"OC": s.law_api_oc, "type": "JSON", **params},
            headers={"User-Agent": s.collect_user_agent},
            timeout=TIMEOUT,
        )
    except httpx.HTTPError as e:
        raise LawApiError(f"법제처 API 연결 실패: {e}") from e
    text = res.text
    if "사용자 정보 검증에 실패" in text:
        raise LawApiError("법제처 API: 사용자 정보 검증 실패. 등록 IP·OC 확인 필요")
    try:
        data: dict[str, Any] = res.json()
    except ValueError as e:
        raise LawApiError(f"법제처 API 응답을 읽지 못했습니다: {text[:100]}") from e
    time.sleep(min(s.collect_delay_sec, 1.0))
    return data


def _as_list(v: Any) -> list[dict[str, Any]]:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def search_admrul(query: str, display: int = 20) -> list[dict[str, Any]]:
    """행정규칙(고시 등) 검색. 최신 발령 순."""
    data = _get(
        "lawSearch.do",
        {"target": "admrul", "query": query, "display": str(display), "sort": "ddes"},
    )
    return _as_list(data.get("AdmRulSearch", {}).get("admrul"))


def admrul_detail(serial: str) -> dict[str, Any]:
    """행정규칙 본문(조문·제개정 이유). 행정규칙일련번호로 조회."""
    data = _get("lawService.do", {"target": "admrul", "ID": serial})
    service: dict[str, Any] = data.get("AdmRulService", data)
    return service


def _ymd_range(lo: date, hi: date) -> str:
    return f"{lo:%Y%m%d}~{hi:%Y%m%d}"


def _pages(target: str, params: dict[str, str], root: str, item: str) -> list[dict[str, Any]]:
    """여러 페이지 검색. 한 페이지 PAGE_SIZE건, 최대 MAX_PAGES쪽까지."""
    out: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        data = _get(
            "lawSearch.do",
            {"target": target, "display": str(PAGE_SIZE), "page": str(page), **params},
        )
        body = data.get(root, {})
        rows = _as_list(body.get(item))
        out.extend(rows)
        total = int(str(body.get("totalCnt") or 0) or 0)
        if not rows or len(out) >= total:
            break
    return out


def search_law_in_force(org: str, lo: date, hi: date) -> list[dict[str, Any]]:
    """법령(법률·시행령·시행규칙) 중 소관부처가 org이고 시행일이 lo~hi인 것."""
    return _pages("law", {"org": org, "efYd": _ymd_range(lo, hi)}, "LawSearch", "law")


def search_law_promulgated(org: str, lo: date, hi: date) -> list[dict[str, Any]]:
    """법령(법률·시행령·시행규칙) 중 소관부처가 org이고 공포일이 lo~hi인 것 (12-08 공포일 기준)."""
    return _pages("law", {"org": org, "ancYd": _ymd_range(lo, hi)}, "LawSearch", "law")


def search_admrul_issued(org: str, lo: date, hi: date) -> list[dict[str, Any]]:
    """행정규칙 중 소관부처가 org이고 발령일이 lo~hi인 것.

    행정규칙 검색은 시행일 범위(efYd)를 무시하고 전체를 돌려줘서(2026-12-01 시험 호출 확인)
    발령일(prmlYd)로 받고, 시행일은 부르는 쪽에서 거른다.
    """
    return _pages(
        "admrul",
        {"org": org, "prmlYd": _ymd_range(lo, hi), "sort": "ddes"},
        "AdmRulSearch",
        "admrul",
    )


def law_detail(mst: str) -> dict[str, Any]:
    """법령 본문(개정문·제개정 이유). 법령일련번호(MST)로 조회."""
    data = _get("lawService.do", {"target": "law", "MST": mst})
    service: dict[str, Any] = data.get("법령", data)
    return service
