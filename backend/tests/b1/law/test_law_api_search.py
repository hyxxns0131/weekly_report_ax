"""B1-12 법제처: 법령(법률·시행령·시행규칙) 검색과 식약처 고시 넓게 찾기.

실제 API를 부르지 않는다. 응답 칸 이름은 2026-12-01 시험 호출 결과를 따르고,
법령명 외 번호·날짜·내용은 모두 가상이다.
"""

from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest

from app.b1_select.law import law_api, summarize
from app.b1_select.law import service as law_service

LO, HI = date(2026, 11, 21), date(2026, 11, 27)  # 보고 기간(토~금). 곧 시행은 12/11까지 (12-08)

CFG: dict[str, Any] = {
    "admrul": ["가상 기준 고시"],
    "law": ["식품 등의 표시ㆍ광고에 관한 법률"],
    "org": "1471000",
    "org_admrul_kinds": ["고시"],
    "org_admrul_keywords": ["식품", "수입"],
    "org_admrul_lookback_days": 365,
}


def _law_row(name: str, mst: str, effective: str) -> dict[str, Any]:
    return {
        "법령명한글": name,
        "법령구분명": "총리령",
        "제개정구분명": "일부개정",
        "공포번호": "09999",
        "공포일자": "20261126",
        "시행일자": effective,
        "법령일련번호": mst,
        "법령상세링크": "/DRF/lawService.do?OC=secret-id&target=law&MST=" + mst,
    }


def _adm_row(
    name: str, serial: str, effective: str, kind: str = "고시", issued: str = "20260824"
) -> dict[str, Any]:
    return {
        "행정규칙명": name,
        "행정규칙종류": kind,
        "제개정구분명": "제정",
        "발령번호": "2026-000",
        "발령일자": issued,
        "시행일자": effective,
        "행정규칙일련번호": serial,
    }


LAW_DETAIL: dict[str, Any] = {
    "제개정이유": {
        "제개정이유내용": [["[일부개정]", "◇ 개정이유 및 주요내용", "  가상 개정 이유"]]
    },
    "개정문": {"개정문내용": [["가상 개정문 1줄", "가상 개정문 2줄"]]},
}


@pytest.fixture
def fake_api(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[str]]:
    calls: dict[str, list[str]] = {"admrul_detail": [], "law_detail": []}
    monkeypatch.setattr(law_service, "get_settings", lambda: SimpleNamespace(law_api_oc="test"))
    monkeypatch.setattr(law_service, "law_targets", lambda: CFG)
    monkeypatch.setattr(law_service, "targets", lambda: CFG["admrul"])
    monkeypatch.setattr(
        law_api,
        "search_admrul",
        lambda q: [
            _adm_row("가상 기준 고시", "A1", "20270101", issued="20261124"),  # 이번 주 공포
            _adm_row(
                "가상 기준 고시", "A0", "20250101", issued="20250101"
            ),  # 기간 밖: 본문 안 부름
        ],
    )
    monkeypatch.setattr(
        law_api,
        "search_admrul_issued",
        lambda org, lo, hi: [
            _adm_row("가상 기준 고시", "A1", "20270101", issued="20261124"),  # 이름 검색과 중복
            _adm_row("가상국산 식용란 수입위생요건", "B1", "20261201"),  # 곧 시행 (12/1)
            _adm_row("가상 화장품 규정", "B2", "20261125"),  # 단어 없음
            _adm_row("가상 식품 위원회 운영 규정", "B3", "20261125", kind="훈령"),  # 종류 다름
            _adm_row("가상 식품 고시(시행 예정)", "B4", "20271111"),  # 공포도 시행도 멀다
        ],
    )
    monkeypatch.setattr(
        law_api,
        "search_law_promulgated",
        lambda org, lo, hi: [
            _law_row("식품 등의 표시ㆍ광고에 관한 법률 시행규칙", "L1", "20261127")
        ],
    )
    monkeypatch.setattr(
        law_api,
        "search_law_in_force",
        lambda org, lo, hi: [
            _law_row(
                "식품 등의 표시ㆍ광고에 관한 법률 시행규칙", "L1", "20261127"
            ),  # 공포 검색과 중복
            _law_row("화장품법 시행규칙", "L2", "20261127"),  # 대상 아님
        ],
    )

    def admrul_detail(serial: str) -> dict[str, Any]:
        calls["admrul_detail"].append(serial)
        return {}

    def law_detail(mst: str) -> dict[str, Any]:
        calls["law_detail"].append(mst)
        return LAW_DETAIL

    monkeypatch.setattr(law_api, "admrul_detail", admrul_detail)
    monkeypatch.setattr(law_api, "law_detail", law_detail)
    return calls


def test_law_api_collects_laws_and_wider_notices(fake_api: dict[str, list[str]]) -> None:
    errors: list[str] = []
    found = law_service._from_law_api(LO, HI, errors)
    assert errors == []
    assert [c.id for c in found] == ["law:A1", "law:A0", "law:B1", "law:lsL1"]
    assert fake_api["admrul_detail"] == ["A1", "B1"]  # 기간 밖·중복은 본문 안 부름
    assert fake_api["law_detail"] == ["L1"]  # 공포·시행 두 검색에 다 나와도 한 번만


def test_from_law_fields_and_no_oc_in_url() -> None:
    row = _law_row("식품 등의 표시ㆍ광고에 관한 법률 시행규칙", "L1", "20261127")
    c = summarize.from_law(row, LAW_DETAIL)
    assert c.kind == "법령(총리령)"
    assert c.number == "09999"
    assert c.promulgated_at == date(2026, 11, 26)
    assert c.effective_at == date(2026, 11, 27)
    assert c.source_url == "https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=L1"
    assert "secret-id" not in (c.source_url or "")
    assert c.articles == "가상 개정문 1줄\n가상 개정문 2줄"
    assert c.ai_summary and "가상 개정 이유" in c.ai_summary


def test_from_law_without_detail_leaves_unknown() -> None:
    c = summarize.from_law(_law_row("식품위생법", "L3", ""), None)
    assert c.effective_at is None and c.ai_summary is None and c.articles is None


def test_admrul_reason_in_dict_is_text() -> None:
    """고시 본문의 제개정 이유가 사전으로 와도 원문 글로 요약한다 (머리줄 제외)."""
    detail = {"제개정이유": {"제개정이유내용": [["◇ 제ㆍ개정 이유", " 가상 고시 개정 이유"]]}}
    c = summarize.from_admrul(_adm_row("가상 기준 고시", "A1", "20261120"), detail)
    assert c.ai_summary == "가상 고시 개정 이유"
