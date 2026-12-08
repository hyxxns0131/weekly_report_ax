"""B2-01 섹션 3 오늘의 팁: 근거가 있을 때만 넣기 / 담당자 확인용 / 고객사 메일 (가상 글)."""

from fastapi.testclient import TestClient

from app.b2_mail.report import section3_tip as s3

GOOD = "가상 표시 조건 안내\n시험성적서를 함께 제출합니다.\n근거: 「가상 고시」 제1조 https://example.com/law/1"


def test_tip_with_basis_goes_in() -> None:
    text = s3.render(GOOD)
    assert text.startswith("   매주 검역 관련하여 참고하시면 좋은 정보들을 안내 드립니다.")
    # 과거 메일 9·10번: 소개 문장 뒤 빈 줄, 앞에 "- " 없이 담당자 글 그대로
    assert (
        "안내 드립니다.\n\n   가상 표시 조건 안내\n   시험성적서를 함께 제출합니다.\n   근거:"
        in text
    )
    assert s3.check_lines(GOOD) == []


def test_tip_keeps_blank_lines_between_paragraphs() -> None:
    """문단 사이 빈 줄은 하나만 남기고, 앞에 "- "를 붙이지 않는다."""
    tip = "1) 첫째 안내\n\n\n2) 둘째 안내\n근거: https://example.com/x"
    text = s3.render(tip)
    assert "   1) 첫째 안내\n\n   2) 둘째 안내\n   근거:" in text
    assert "- 1)" not in text


def test_tip_without_link_or_basis_line_is_left_out() -> None:
    for tip in ("근거: 「가상 고시」 제1조", "가상 안내 https://example.com/law/1"):
        assert s3.render(tip) == ""  # 섹션을 뺀다
        assert "근거(" in s3.check_lines(tip)[0]


def test_latest_marker_is_flagged() -> None:
    tip = GOOD + " · 최신본 확인 필요"
    assert "가상 표시 조건 안내" in s3.render(tip)
    assert "최신본을 확인해 주세요" in s3.check_lines(tip)[0]


def test_no_tip() -> None:
    assert s3.render(None) == ""  # 섹션을 뺀다
    assert "검역 정보 섹션을 메일에서 뺐어요" in s3.check_lines(None)[0]  # 화면 확인 목록에만


def test_saved_tip_used_in_report(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    assert (
        client.put(f"/api/b2/runs/{run_id}/tip", json={"tip": GOOD}, headers=h).status_code == 200
    )
    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h).json()
    assert "가상 표시 조건 안내" in rep["text"].split("3. ")[-1]


def test_old_site_line_becomes_source_link() -> None:
    """12/8 미팅: "국가법령정보센터: 주소" 줄은 메일에서 "출처: 국가법령정보센터"(이름에 링크)로."""
    from app.b2_mail.send.mail_html import to_html

    tip = "1) 가상 팁 내용\n근거: 「가상 법」 (조항 확인 필요)\n국가법령정보센터: https://www.law.go.kr/x"
    body = s3.render(tip)
    assert "   출처: 국가법령정보센터 https://www.law.go.kr/x" in body
    assert "국가법령정보센터:" not in body
    assert '출처: <a href="https://www.law.go.kr/x">국가법령정보센터</a>' in to_html(body)
    # 출처·근거 줄과 이미 새 모양인 줄은 그대로
    same = "1) 팁\n출처: 국가법령정보센터 https://www.law.go.kr/x"
    assert s3.render(same).endswith("   출처: 국가법령정보센터 https://www.law.go.kr/x")
