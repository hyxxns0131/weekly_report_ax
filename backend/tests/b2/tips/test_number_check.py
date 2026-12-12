"""팁 숫자 검사: 원문과 같은 값을 다르게 쓴 숫자는 '확인 필요'를 붙이지 않는다 (12/12 KHW).
글은 가상이다."""

from app.b2_mail.tips.writer import _flag_numbers, known_numbers

WARN = "원문에 없는 숫자: {value}"


def test_two_digit_year_counts_as_full_year() -> None:
    src = "식품위생법 제47조의2 관련, '17. 5. 23. 부로 시행. '26. 12. 11. 9:00 기준 리스트"
    text = "2026년 12월 11일 기준으로 공지\n2017년 5월 23일부터 시행"
    out, warnings = _flag_numbers(text, src, WARN)
    assert warnings == [] and "확인 필요" not in out


def test_joined_date_split_into_parts() -> None:
    assert {"2026", "12", "11"} <= known_numbers("공지일 2026.12.11")


def test_measured_values_not_split() -> None:
    """검출값은 쪼개지 않는다: 2.2를 2로 바꿔 쓰면 잡아야 한다."""
    src = "납 부적합[기준:0.5mg/L이하, 결과:2.2mg/L]"
    out, warnings = _flag_numbers("결과 2mg/L", src, WARN)
    assert warnings == [WARN.format(value="2")] and out.endswith("(확인 필요)")


def test_unknown_year_still_flagged() -> None:
    _, warnings = _flag_numbers("2025년부터 시행", "'26. 12. 11. 기준", WARN)
    assert warnings == [WARN.format(value="2025")]


def test_month_day_without_year_split() -> None:
    """연도 없이 쓴 날짜(12.11)를 AI가 '12월 11일'로 풀어도 확인 필요를 붙이지 않는다."""
    src = "12.11(목)부터 신청 접수, 마감 12/24"
    out, warnings = _flag_numbers("12월 11일부터 접수, 12월 24일 마감", src, WARN)
    assert warnings == [] and "확인 필요" not in out


def test_measured_value_with_space_unit_not_split() -> None:
    """'2.2 mg'처럼 단위가 띄어 써 있어도 날짜로 보지 않는다."""
    assert "2" not in known_numbers("결과: 2.2 mg/kg")
