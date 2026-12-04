"""B2-05 본문 글 → HTML 변환 (표·이스케이프·링크)."""

from app.b2_mail.send.mail_html import to_html, to_plain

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


def test_highlight_marks_become_yellow() -> None:
    """형광펜 '==글자==' → 노란 바탕, 칸 전체면 칸 바탕 (과거 메일 1·4·8·10번, 12/3 KHW)."""
    out = to_html(
        "  이번 개정은 ==농/임/수산물 수입== 화주 참고\n"
        "| 구분 | 대상 |\n|---|---|\n| ==추가국== | ==EU 4개국== |"
    )
    assert '<span style="background:#ffff00">농/임/수산물 수입</span>' in out
    assert out.count('background:#ffff00">추가국</td>') == 1
    assert "==" not in out


def test_same_maker_row_is_highlighted() -> None:
    """같은 제조사 표시가 든 행은 행 전체를 칠한다 (과거 메일 2번)."""
    body = "| 제조국가 | 관련 화주 |\n|---|---|\n| 베트남 | A사 【같은 제조사】 |\n| 중국 | B사 |"
    out = to_html(body)
    same = out.split("<tr>")[2]
    other = out.split("<tr>")[3]
    assert same.count("background:#ffff00") == 2 and "background:#ffff00" not in other


def test_plain_text_drops_highlight_marks() -> None:
    assert to_plain("| ==a== | ==== |\n==글== 끝") == "| a |  |\n글 끝"


def test_past_mail_layout_title_heading_and_labels() -> None:
    """과거 메일 모양: 섹션 제목 12pt 굵게, '# 제목' 굵게, 검사지시 항목 이름 굵게."""
    body = (
        "1. 수입식품 부적합 내역 (부적합일자 : 11/16~11/20)\n"
        "   # 겨울철 수입수산물 검사강화\n"
        "     1) 검사기간 : 별도 해제 시 까지\n"
        "     1) 다른 번호 줄은 그대로"
    )
    out = to_html(body)
    assert '<span style="font-size:12pt;font-weight:bold">1. 수입식품 부적합 내역' in out
    assert "<b># 겨울철 수입수산물 검사강화</b>" in out
    assert "<b>1) 검사기간 :</b> 별도 해제 시 까지" in out
    assert "<b>1) 다른" not in out


def test_bold_and_underline_marks() -> None:
    out = to_html("  **2026년 12월 31일부터** 표시 __의무__ ==**요약**==")
    assert "<b>2026년 12월 31일부터</b>" in out and "<u>의무</u>" in out
    assert '<span style="background:#ffff00"><b>요약</b></span>' in out
    assert to_plain("**굵게** __밑줄__ ==**둘 다**==") == "굵게 밑줄 둘 다"


def test_same_maker_row_red_text_and_green_head() -> None:
    body = "| 제조국가 | 관련 화주 |\n|---|---|\n| 베트남 | A사 【같은 제조사】 |"
    out = to_html(body)
    assert "background:#e2efda" in out.split("<tr>")[1]
    assert "color:#c00000" in out.split("<tr>")[2]


def test_marks_inside_url_are_not_decoration() -> None:
    """주소 속 ==·**·__는 꾸밈이 아니다: 링크가 잘리거나 칠해지지 않는다 (12/4 #92 리뷰)."""
    a = "https://example.com/file__name__v2"
    b = "https://example.com/list?a=b==&c=d=="
    out = to_html(f"  참고 {a} 와 {b}")
    assert f'<a href="{a}">' in out
    assert f'<a href="{b.replace("&", "&amp;")}">' in out
    assert "<u>" not in out and "background:#ffff00" not in out
    assert to_plain(f"참고 {a} 와 {b}") == f"참고 {a} 와 {b}"


def test_decoration_around_url_still_works() -> None:
    """꾸밈이 주소를 감싸면(주소 바로 뒤에서 닫힘) 꾸밈으로 본다."""
    out = to_html("  ==출처 https://example.com/a== 와 **https://example.com/b**")
    assert '<span style="background:#ffff00">출처 <a href="https://example.com/a">' in out
    assert '<b><a href="https://example.com/b">' in out
    assert to_plain("==보기 https://example.com/a==") == "보기 https://example.com/a"
    # 앞에서 열린 꾸밈이 없으면 주소 끝 ==는 주소다
    assert to_plain("토큰 https://example.com/?t=ab==") == "토큰 https://example.com/?t=ab=="
