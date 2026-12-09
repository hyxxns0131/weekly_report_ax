"""고객사 이름 옆 괄호 'A사(와인)': 걸린 키워드를 입력된 글자 그대로 (12-09)."""

from app.b1_select.match import reason
from app.b1_select.match.customers import Customer, Keyword, typed_words
from app.b1_select.match.reason import words_in


def _manual() -> Customer:
    # 화면에 "영국: 와인, 위스키"로 입력 → 키워드는 표준 이름(과실주), 입력 단어는 words에 남음
    return Customer(
        customer_id="M001",
        display_name="A사",
        keywords=[
            Keyword(origin_country="영국", food_type="과실주"),
            Keyword(origin_country="영국", food_type="위스키"),
        ],
        words=["와인", "위스키"],
        makers=["가상 증류소 X"],
        manual=True,
    )


def test_standard_name_shows_typed_word() -> None:
    why = reason.origin_food_type_reason("영국", "과실주", "A사")
    assert typed_words(_manual(), words_in(why)) == ["와인"]


def test_origin_diff_shows_typed_word() -> None:
    why = reason.origin_diff_reason("과실주", "중국", ["영국"], "A사")
    assert typed_words(_manual(), words_in(why)) == ["와인"]


def test_maker() -> None:
    why = reason.maker_reason("가상 증류소 X", "A사")
    assert typed_words(_manual(), words_in(why)) == ["가상 증류소 X"]


def test_drive_keyword_as_written() -> None:
    drive = Customer(
        customer_id="C001",
        display_name="B사",
        keywords=[Keyword(origin_country=None, food_type="일반증류주")],
    )
    why = reason.food_type_only_reason("일반증류주", "B사")
    assert typed_words(drive, words_in(why)) == ["일반증류주"]


def test_manual_add_has_no_keyword() -> None:
    assert typed_words(_manual(), words_in("담당자가 직접 추가")) == []
