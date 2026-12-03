"""B2-05 본문 글 → HTML 변환 (표·이스케이프·링크)."""

from app.b2_mail.send.mail_html import to_html

BODY = """수신자 제위

  ■ 부적합 (1건)
   | 제조국가 | 제조/수출회사 | 위반 내역 | 출처 |
   |---|---|---|---|
   | 중국 | <ABC> & Co. | 이산화황 초과 | https://example.com/a?b=1 |
감사합니다."""


def test_table_lines_become_html_table() -> None:
    out = to_html(BODY)
    assert out.count("<table") == 1
    assert out.count("<tr>") == 2  # 머리줄 + 1건, |---| 줄은 빠짐
    assert '<th style="' in out and "제조국가</th>" in out
    assert "---" not in out


def test_text_is_escaped_and_urls_linked() -> None:
    out = to_html(BODY)
    assert "&lt;ABC&gt; &amp; Co." in out
    assert "<ABC>" not in out
    assert '<a href="https://example.com/a?b=1">출처</a>' in out  # 표 칸 주소 → "출처" 글자
    assert ">https://" not in out  # 주소 글자는 보이지 않는다


def test_plain_lines_keep_breaks_and_indent() -> None:
    out = to_html(BODY)
    assert "수신자 제위<br>" in out
    assert "&nbsp;&nbsp;■ 부적합 (1건)<br>" in out
    assert out.rstrip().endswith("</html>")


def test_source_lines_become_word_links() -> None:
    body = (
        "  출처: 수입식품정보마루 → 수입식품부적합 목록 https://impfood.example/list\n"
        "     출처: https://law.example/1\n"
        "     출처: 확인 필요\n"
        "  자세한 내용은 https://mid.example/x 참고"
    )
    out = to_html(body)
    # 이름이 있으면 이름에 링크
    assert (
        '출처: <a href="https://impfood.example/list">수입식품정보마루 → 수입식품부적합 목록</a>'
        in out
    )
    # 주소만 있으면 "출처" 글자 하나
    assert '&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="https://law.example/1">출처</a><br>' in out
    assert "출처: 확인 필요<br>" in out  # 주소 없으면 그대로
    assert '자세한 내용은 <a href="https://mid.example/x">출처</a> 참고' in out
    assert ">https://" not in out


def test_food_type_cell_breaks_line() -> None:
    body = "| 식품유형/품목명 | 위반 |\n|---|---|\n| [가공식품] 샘플 과자 | 세균수 |"
    out = to_html(body)
    assert "[가공식품]<br>샘플 과자</td>" in out
    assert "<th" in out and "[가공식품]<br>" not in out.split("<td")[0]  # 머리줄은 그대로
