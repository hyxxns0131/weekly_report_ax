"""B1-13 고시 원문 링크는 공개 화면 주소 (12-07).

OPEN API 주소(DRF/lawService.do)는 OC 없이 브라우저로 열면 "사용자 인증에 실패"가 뜬다.
"""

from app.b1_select.law.summarize import from_admrul


def test_admrul_link_is_public_page_not_open_api() -> None:
    row = {
        "행정규칙일련번호": "2100000000001",
        "행정규칙명": "가상 고시",
        "행정규칙상세링크": "/DRF/lawService.do?OC=secret-id&target=admrul&ID=2100000000001",
    }
    url = from_admrul(row, None).source_url
    assert url == "https://www.law.go.kr/LSW/admRulInfoP.do?admRulSeq=2100000000001"
    assert url is not None and "OC=" not in url and "/DRF/" not in url


def test_no_serial_skips_open_api_link() -> None:
    row = {
        "행정규칙명": "가상 고시",
        "행정규칙상세링크": "https://www.law.go.kr/DRF/x?OC=secret-id",
    }
    assert from_admrul(row, None).source_url is None
