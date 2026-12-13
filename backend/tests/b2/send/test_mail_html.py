"""B2-05 본문 글 → HTML 변환 (표·이스케이프·링크)."""

import re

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
    assert '<th bgcolor="#e2efda" style="' in out and "제조국가</th>" in out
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


def test_named_links_put_link_on_the_word() -> None:
    """12/8 미팅: 부적합 표 제조사명·검사지시 제목에 원문 링크. "[글자](주소)" → 그 글자 링크."""
    body = (
        "| 제조국가 | 제조/수출회사 |\n|---|---|\n"
        "| 영국 | [가상 증류소 X](https://ex.example/u/1?a=1&b=2) 【같은 제조사】 |\n"
        "   # [[가상] 통관단계 검사지시](https://ex.example/i/1)\n"
        "  **[굵은 링크](https://ex.example/z)** 와 https://ex.example/bare"
    )
    out = to_html(body)
    assert '<a href="https://ex.example/u/1?a=1&amp;b=2">가상 증류소 X</a> 【같은 제조사】' in out
    assert '<a href="https://ex.example/i/1">[가상] 통관단계 검사지시</a></b>' in out  # 제목은 굵게
    assert '<b><a href="https://ex.example/z">굵은 링크</a></b>' in out  # 꾸밈 안 링크
    assert '<a href="https://ex.example/bare">출처</a>' in out  # 맨 주소는 그대로 "출처"
    assert ">https://" not in out and "](" not in out


def test_named_link_cell_is_not_read_as_food_type() -> None:
    """ "[[가상] 회사](주소)" 칸을 "[식품유형] 품목명"으로 읽어 줄을 바꾸지 않는다."""
    out = to_html("| 회사 |\n|---|\n| [[가상] 회사](https://ex.example/1) |")
    assert '<a href="https://ex.example/1">[가상] 회사</a></td>' in out
    assert "<br>" not in out.split("<table")[1]


def test_plain_copy_keeps_named_link_address() -> None:
    """일반 글 복사본은 링크를 "글자 (주소)"로 풀어 주소를 잃지 않는다."""
    body = (
        "| 회사 |\n|---|\n| [가상 회사](https://ex.example/1) |\n   # [제목](https://ex.example/2)"
    )
    text = to_plain(body)
    assert "| 가상 회사 (https://ex.example/1) |" in text
    assert "   # 제목 (https://ex.example/2)" in text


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
    assert '<span style="background-color:#ffff00">농/임/수산물 수입</span>' in out
    assert out.count('background-color:#ffff00">추가국</td>') == 1
    assert "==" not in out


def test_same_maker_row_is_highlighted() -> None:
    """같은 제조사 표시가 든 행은 행 전체를 칠한다 (과거 메일 2번)."""
    body = "| 제조국가 | 관련 화주 |\n|---|---|\n| 베트남 | A사 【같은 제조사】 |\n| 중국 | B사 |"
    out = to_html(body)
    same = out.split("<tr>")[2]
    other = out.split("<tr>")[3]
    assert same.count("background-color:#ffff00") == 2 and "background-color:#ffff00" not in other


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
    assert '<span style="background-color:#ffff00"><b>요약</b></span>' in out
    assert to_plain("**굵게** __밑줄__ ==**둘 다**==") == "굵게 밑줄 둘 다"


def test_same_maker_row_red_text_and_green_head() -> None:
    body = "| 제조국가 | 관련 화주 |\n|---|---|\n| 베트남 | A사 【같은 제조사】 |"
    out = to_html(body)
    assert "background-color:#e2efda" in out.split("<tr>")[1]
    assert "color:#c00000" in out.split("<tr>")[2]


def test_marks_inside_url_are_not_decoration() -> None:
    """주소 속 ==·**·__는 꾸밈이 아니다: 링크가 잘리거나 칠해지지 않는다 (12/4 #92 리뷰)."""
    a = "https://example.com/file__name__v2"
    b = "https://example.com/list?a=b==&c=d=="
    out = to_html(f"  참고 {a} 와 {b}")
    assert f'<a href="{a}">' in out
    assert f'<a href="{b.replace("&", "&amp;")}">' in out
    assert "<u>" not in out and "background-color:#ffff00" not in out
    assert to_plain(f"참고 {a} 와 {b}") == f"참고 {a} 와 {b}"


def test_decoration_around_url_still_works() -> None:
    """꾸밈이 주소를 감싸면(주소 바로 뒤에서 닫힘) 꾸밈으로 본다."""
    out = to_html("  ==출처 https://example.com/a== 와 **https://example.com/b**")
    assert '<span style="background-color:#ffff00">출처 <a href="https://example.com/a">' in out
    assert '<b><a href="https://example.com/b">' in out
    assert to_plain("==보기 https://example.com/a==") == "보기 https://example.com/a"
    # 앞에서 열린 꾸밈이 없으면 주소 끝 ==는 주소다
    assert to_plain("토큰 https://example.com/?t=ab==") == "토큰 https://example.com/?t=ab=="


# 과거 메일 2번 모양: 머리줄 2줄("검사 대상"이 두 칸 위), 분류·관련 화주 세로 합치기 (12/4 KHW)
MERGED = "\n".join(
    [
        "| 검사 대상 | < | 검사 항목 | 관련 화주 |",
        "| 분류 | 품목명 | ^ | ^ |",
        "|---|---|---|---|",
        "| 농산물 | 고사리 | 납 // 카드뮴 | ==A사== |",
        "| ^ | 깐도라지 | 이산화황 | ^ |",
        "| ^ | 당근 | 농약(514종) | ^ |",
        "| 축산물 | 소고기 | 동물용의약품 | B사 |",
    ]
)


def _rows(out: str) -> list[str]:
    return out.split("<tr>")[1:]


def test_merged_header_two_rows() -> None:
    rows = _rows(to_html(MERGED))
    assert len(rows) == 6
    assert 'colspan="2">검사 대상</th>' in rows[0]
    assert 'rowspan="2">검사 항목</th>' in rows[0]
    assert 'rowspan="2">관련 화주</th>' in rows[0]
    assert rows[1].count("<th") == 2  # 분류 | 품목명
    assert "<th" not in rows[2]  # 본문 첫 행부터는 td


def test_merged_body_rowspan() -> None:
    rows = _rows(to_html(MERGED))
    assert 'rowspan="3">농산물</td>' in rows[2]
    assert "background-color:#ffff00" in rows[2] and 'rowspan="3">A사</td>' in rows[2]
    assert rows[3].count("<td") == 2  # 깐도라지 | 이산화황
    assert "^" not in "".join(rows)
    assert "<td" in rows[5] and "rowspan" not in rows[5]


def test_cell_line_break() -> None:
    assert "납<br>카드뮴" in to_html(MERGED)
    assert "| 농산물 | 고사리 | 납 / 카드뮴 | A사 |" in to_plain(MERGED)


def test_merge_marks_in_plain_text() -> None:
    """복사용 일반 글: ^ 칸은 위 칸 글자로 채우고 < 칸은 비운다."""
    lines = to_plain(MERGED).split("\n")
    assert lines[0] == "| 검사 대상 |  | 검사 항목 | 관련 화주 |"
    assert lines[1] == "| 분류 | 품목명 | 검사 항목 | 관련 화주 |"
    assert lines[4] == "| 농산물 | 깐도라지 | 이산화황 | A사 |"


def test_merge_mark_without_target_is_empty_cell() -> None:
    """위·왼쪽에 합칠 칸이 없거나 머리줄과 본문 사이면 빈 칸으로 그린다."""
    rows = _rows(to_html("| < | 이름 |\n|---|---|\n| ^ | 값 |"))
    assert rows[0].count("<th") == 2 and "&lt;" not in rows[0]
    assert rows[1].count("<td") == 2 and "^" not in rows[1]


def test_up_under_wide_cell_keeps_table_shape() -> None:
    """옆으로 합친 칸 밑의 ^는 합치지 않고 빈 칸으로 둔다 (그 줄 칸이 사라지지 않게)."""
    rows = _rows(to_html("| 가 | 나 | 다 |\n|---|---|---|\n| A | < | B |\n| ^ | ^ | C |"))
    assert 'colspan="2">A</td>' in rows[1]
    assert rows[2].count("<td") == 3 and "rowspan" not in "".join(rows)


def test_left_beside_tall_cell_keeps_table_shape() -> None:
    """위아래로 합친 칸 옆의 <는 합치지 않고 빈 칸으로 둔다."""
    rows = _rows(to_html("| 가 | 나 |\n|---|---|\n| A | B |\n| ^ | < |"))
    assert 'rowspan="2">A</td>' in rows[1]
    assert rows[2].count("<td") == 1 and "colspan" not in "".join(rows)


def test_escaped_mark_is_literal() -> None:
    r"""칸에 \^ 나 \< 만 쓰면 합치지 않고 기호 글자 그대로 보인다."""
    body = "| 가 | 나 |\n|---|---|\n| A | B |\n| \\^ | \\< |"
    rows = _rows(to_html(body))
    assert rows[2].count("<td") == 2 and ">^</td>" in rows[2] and ">&lt;</td>" in rows[2]
    assert "| ^ | < |" in to_plain(body)


def test_long_column_gets_width_for_outlook() -> None:
    """글이 긴 열에만 width를 적는다 (Outlook은 max-width를 무시).

    주소는 "출처"로 재서 넓히지 않는다.
    """
    long = "이산화황 기준 초과 검출 및 표시기준 위반으로 부적합 판정을 받은 제품입니다"
    url = "https://impfood.mfds.go.kr/CFCII02F02/getCntntsDetail?cntntsSn=673383&page=1"
    rows = _rows(to_html(f"| 국가 | 위반 내역 | 출처 |\n|---|---|---|\n| 중국 | {long} | {url} |"))
    cells = rows[1].split("<td")[1:]
    assert 'width="320"' in cells[1]
    assert "width=" not in cells[0] and "width=" not in cells[2]


def test_short_table_has_no_width() -> None:
    assert "width=" not in to_html("| 가 | 나 |\n|---|---|\n| 짧은 글 | [가공식품] 과자 |")


def test_table_keeps_shape_in_other_mail_programs() -> None:
    """2단계 복사 안정화: 받는 쪽(네이버·Outlook 등)이 style을 덜 읽어도 표 모양이 남게.

    표에 border·cellpadding·cellspacing 속성, 머리줄·형광펜 칸에 bgcolor를 같이 달고,
    바탕색은 background-color로 쓴다.
    """
    out = to_html("| 국가 | 회사 |\n|---|---|\n| ==중국== | A사 |")
    assert '<table border="1" cellpadding="4" cellspacing="0" style="' in out
    assert '<th bgcolor="#e2efda" style="' in out
    assert '<td bgcolor="#ffff00" style="' in out
    assert "background:" not in out


def test_plain_copy_has_no_marks() -> None:
    """[복사]의 글자만 버전(메모장 등)에는 꾸밈·링크 표기 기호가 남지 않는다."""
    body = "   # [「가상 고시」 일부개정](https://example.com/law/1)\n   ==# 요약 : **가상**=="
    plain = to_plain(body)
    assert "[「가상 고시」 일부개정]" not in plain and "==" not in plain and "**" not in plain
    assert "「가상 고시」 일부개정 (https://example.com/law/1)" in plain


def test_marks_put_positions_on_lines_and_cells() -> None:
    """3단계 메일 모양에서 바로 고치기: 미리보기에만 줄·칸 위치 표시. 복사용에는 없다."""
    body = "안내\n\n| 국가 | 회사 |\n|---|---|\n| 중국 | A사 |\n| ^ | B사 |\n끝"
    marked = to_html(body, marks=True)
    assert '<span data-line="0">안내</span><br>' in marked
    assert '<span data-line="1">&nbsp;</span><br>' in marked  # 빈 줄도 누를 수 있게
    assert '<span data-line="6">끝</span>' in marked
    assert 'data-start="2" data-heads="1"' in marked
    assert ' data-r="0" data-c="1" style=' in marked  # 머리줄
    assert ' data-r="1" data-c="0" style=' in marked and 'rowspan="2"' in marked
    assert 'data-r="2" data-c="0"' not in marked  # 합쳐진 칸은 그리지 않는다
    assert ' data-r="2" data-c="1" style=' in marked
    plain = to_html(body)
    assert "data-" not in plain
    # 위치 표시만 다르고 나머지 모양은 같다
    stripped = re.sub(r'<span data-line="\d+">(.*?)</span>', r"\1", marked)
    stripped = re.sub(r' data-[a-z]+="\d+"', "", stripped).replace("&nbsp;<br>", "<br>")
    assert stripped == plain


def test_stray_placeholder_char_does_not_break_render() -> None:
    # 붙여넣기 등으로 자리표 글자(\x00)가 본문에 섞여도 메일 모양이 멈추지 않는다 (12/8 리뷰)
    html = to_html("가\x007\x00나 https://a.kr", marks=True)
    assert "가7나" in html
    assert 'href="https://a.kr"' in html


def test_double_pipes_count_like_screen() -> None:
    # "|| a | b ||"는 화면(tableText.splitCells)과 같이 2칸 (12/8 리뷰)
    html = to_html("|| 가 | 나 ||\n|---|---|\n| 1 | 2 |", marks=True)
    assert 'data-c="1"' in html
    assert 'data-c="2"' not in html


def test_photo_placeholder_line_becomes_box() -> None:
    out = to_html("   [사진: 위반 제품 사진]")
    assert "📷 사진 넣을 자리: 위반 제품 사진" in out
    assert "dashed" in out


def test_bold_whole_type_cell_stays_bold_on_both_lines() -> None:
    """칸 통째로 굵게: "[제품구분] 품목"도, 칸 안 줄바꿈( // )을 넘어도
    "**"가 글자로 남지 않는다 (12/10)."""
    for cell in ("**[기구] 가상 용기**", "**[기구] // 가상 용기**"):
        out = to_html(f"| 제품명 |\n|---|\n| {cell} |")
        assert "**" not in out
        assert "<b>[기구]</b><br><b>가상 용기</b>" in out


def test_underscores_in_cell_link_are_not_marks() -> None:
    """칸 안 주소 속 "__"는 꾸밈 표시로 세지 않는다 (#132 리뷰, 12/10).
    맨 주소에 "__"가 덧붙거나, 링크 글자 뒤에 "__"가 남거나, 다음 줄에 밑줄이 생기지 않는다."""
    out = to_html("| 출처 |\n|---|\n| https://ex.com/a__b // 품목 |")
    assert 'href="https://ex.com/a__b"' in out
    assert "<u>" not in out
    out = to_html("| 회사 |\n|---|\n| [가상 회사](https://ex.com/x__y) |")
    assert 'href="https://ex.com/x__y">가상 회사</a></td>' in out
    out = to_html("| 회사 |\n|---|\n| **[가상 회사](https://ex.com/x__y) // 2줄** |")
    assert "**" not in out and "__" not in out.replace("x__y", "")


def test_marks_title_and_photo_lines_for_block_editing() -> None:
    """메일 모양 고치기: 섹션 제목·사진 자리 줄만 data-kind를 단다 (12/10)."""
    from app.b2_mail.send.mail_html import _layout

    name = _layout()[0][0]
    out = to_html(f"1. {name}\n   안내 글\n   [사진: 가상 사진]", marks=True)
    assert '<span data-line="0" data-kind="title">' in out
    assert '<span data-line="1">' in out
    assert '<span data-line="2" data-kind="photo">' in out
    assert "data-kind" not in to_html(f"1. {name}")
