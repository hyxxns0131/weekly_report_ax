"""B2-01 부적합·검사지시 섹션: 본문 / 담당자 확인용 / 고객사 메일 (샘플, 가상 A사·B사)."""

from datetime import date

from app.b2_mail.input import load_customer_names, load_selection
from app.b2_mail.report import section1_unfit as s1
from app.core.schema import Confidence, Label, SelectedItem

EMPTY = "이번 주 해당 없음."


def _sample() -> tuple[list[SelectedItem], dict[str, str]]:
    return load_selection(0, None, "sample").items, load_customer_names(None, "sample")


def _item(items: list[SelectedItem], key: str) -> SelectedItem:
    return next(i for i in items if i.raw.id.endswith(key))


def _body(picked: list[SelectedItem], names: dict[str, str]) -> str:
    """담당자용 부적합 섹션 + 검사지시 섹션 본문."""
    return s1.render_unfit(picked, names, EMPTY) + "\n" + s1.render_inspection(picked, names)


def _both(items: list[SelectedItem], names: dict[str, str]) -> tuple[str, str]:
    """(본문, 담당자 확인 목록)."""
    picked = s1.pick(items)
    check = "\n".join(s1.check_lines(picked, names, s1.pick_review(items)))
    return _body(picked, names), check


def test_staff_body_has_related_only_and_same_maker_first() -> None:
    items, names = _sample()
    body = s1.render_unfit(s1.pick(items), names, EMPTY)
    assert body.startswith(
        "  지난주, 고객사에서 수입이력이 있는 식품유형과 유사한"
    )  # 과거 메일 말투
    assert "■" not in body  # 섹션 제목이 따로 있어 묶음 머리줄은 없다
    assert body.index("샘플 위스키") < body.index("샘플 레드와인")  # 같은 제조사 건이 먼저
    # 과거 메일처럼 표 모양: 머리줄 + 한 건 한 줄
    # 출처 칸 없이 제조/수출회사 글자에 원문 링크 (12/8 미팅: 표가 넓어지지 않게)
    assert (
        "| 제조국가 | 제조/수출회사 | 식품유형/품목명 | 위반 내역 (부적합 사유) | 관련 화주 |"
    ) in body
    assert "| 출처 |" not in body
    assert "부적합일자 |" not in body  # 과거 메일처럼 칸 없음 (섹션 제목에 기간)
    assert (
        "| **영국** | [가상 증류소 X](https://example.com/sample/unfit/1)"
        " | [위스키] 샘플 위스키 12년"
        " | 메탄올 기준 초과 (가상 값) | **A사 【같은 제조사】** |"
    ) in body
    assert "수입 이력:" not in body and "키워드)" not in body  # 관련 화주는 이름만, 근거 문장 없음
    assert "통관단계 검사지시" not in body  # 검사지시는 별도 섹션
    assert "샘플 쌀과자" not in body  # 검토 필요 항목은 본문에 넣지 않는다


def test_inspection_is_own_section_like_past_mails() -> None:
    """검사지시: 과거 메일처럼 소개 / # 제목 / 1) 기간 / 2) 대상 표 / 3) 관련화주 / 끝 문장 2개."""
    items, names = _sample()
    body = s1.render_inspection(s1.pick(items), names)
    # 섹션 맨 위 출처 줄은 없다 (과거 메일, 12/5 대조) — 출처는 건마다
    assert body.startswith("  수입 검역 시 검사 정보가 있어 안내드립니다.\n\n   # ")
    assert "수입식품정보마루" not in body
    # 제목 글자에 원문 링크, 따로 "출처:" 줄은 없다 (12/8 미팅)
    assert (
        "   # [[가상] 통관단계 검사지시](https://example.com/sample/inspection/1)\n"
        "     1) 검사기간 : 2026.11.20.~2027.02.19.\n"
        "     2) 검사 대상 및 항목\n"
        "     | 원산지 | 대상식품 | 검사항목 |\n"
        "     |---|---|---|\n"
        "     | 태국 | 소스 | 확인 필요 |\n"
        "     3) 관련화주 : B사\n"
    ) in body
    assert "출처:" not in body
    assert body.endswith("사설기관은 검사가 조금 더 빠르지만 검사비용이 발생합니다.")
    mine = [i for i in s1.pick(items) if "C002" in s1.matched_ids(i)]
    mail = s1.render_inspection(mine, names, show_customers=False)
    assert "관련화주" not in mail and "     | 태국 | 소스 | 확인 필요 |" in mail


def test_linked_marks_missing_source_and_keeps_link_shape() -> None:
    """주소가 없으면 "(출처 확인 필요)", 링크 모양을 깨는 글자는 바꾼다."""
    assert s1.linked("가상 회사", None) == "가상 회사 (출처 확인 필요)"
    assert s1.linked("[가상] 제목", "https://ex.example/a") == "[[가상] 제목](https://ex.example/a)"
    assert s1.linked("짝[안 맞음", "https://ex.example/a") == "[짝(안 맞음](https://ex.example/a)"
    assert (
        s1.linked("회사", "https://ex.example/a (1)|b")
        == "[회사](https://ex.example/a%20%281%29%7Cb)"
    )


def test_inspection_period_wording() -> None:
    """기간: 원문 날짜 그대로 / 시작만 → '~ 별도 해제 시까지' / 없음 → 과거 메일 3·5번 문구."""
    items, names = _sample()
    item = _item(items, "inspection-1")
    assert item.extracted is not None
    assert s1.period_text(item) == "2026.11.20.~2027.02.19."  # 과거 메일 9번 모양
    item.extracted.period_end = None
    assert s1.period_text(item) == "2026.11.20.~별도 해제 시까지"
    item.extracted.period_start = None
    assert s1.period_text(item) == "별도 해제 시 까지 (매 수입건 마다)"
    assert s1.open_period(item)
    item.extracted.period_end = date(2026, 12, 31)
    assert s1.period_text(item) == "확인 필요~2026.12.31."  # 시작일은 만들지 않는다


def test_open_period_uses_standard_wording_without_check_line() -> None:
    """원문에 기간이 없으면 과거 메일 문구로 쓰고, 화면 확인 줄은 띄우지 않는다 (12/3)."""
    items, names = _sample()
    item = _item(items, "inspection-1")
    assert item.extracted is not None
    picked = s1.pick(items)
    item.extracted.period_start = item.extracted.period_end = None
    assert not any("검사기간이 원문에 없는" in x for x in s1.check_lines(picked, names, []))
    assert "1) 검사기간 : 별도 해제 시 까지 (매 수입건 마다)" in s1.render_inspection(picked, names)


def test_inspection_without_customer_says_so() -> None:
    items, names = _sample()
    item = _item(items, "inspection-1")
    assert s1._insp_customers(item, names) == "B사"
    assert s1._insp_customers(item, {}) == "C002"
    item.matches = []
    assert s1._insp_customers(item, names) == "해당 제품을 수입하는 고객사는 없습니다."


def test_review_items_listed_in_check_block() -> None:
    items, names = _sample()
    _, check = _both(items, names)
    assert "■ 검토 필요 · 선별 확인 후 반영 (1건)" in check
    assert "샘플 쌀과자 / 사유: 식품유형은 맞지만" in check


def test_blank_fields_show_check_needed() -> None:
    items, names = _sample()
    text = s1.render_inspection(s1.pick(items), names)
    assert "| 태국 | 소스 | 확인 필요 |" in text  # 검사항목(원문에 없음) → 확인 필요


def test_name_falls_back_to_title_then_check_needed() -> None:
    """이름 자리: 제품명 → (없으면) 원문 제목 → (둘 다 없으면) "확인 필요"."""
    items, _ = _sample()
    item = _item(items, "inspection-1")
    assert item.extracted is not None

    item.extracted.food_type_std = item.extracted.food_type_raw = None
    assert s1._product(item) == "[가상] 통관단계 검사지시"  # 식품유형도 없는 안내문: 제목만

    item.raw.title = ""
    assert s1._product(item) == "확인 필요"

    item.extracted.product_name_ko = "가상 칠리소스"  # 제품명은 있고 식품유형만 없음
    assert s1._product(item) == "[확인 필요] 가상 칠리소스"


def test_final_values_override_ai() -> None:
    items, names = _sample()
    whisky = _item(items, "unfit-1")
    whisky.matches[0].final_matched = False  # 담당자가 A사 관련을 지움
    rice = _item(items, "unfit-3")
    rice.selection.final_label = Label.relevant  # 담당자가 검토 필요 → 관련으로 확정
    rice.matches[0].final_matched = True  # b1 고객사 판단 화면에서 B사 [유지]
    body, check = _both(items, names)
    assert "[과자] 샘플 쌀과자 | 산가 기준 초과 (가상 값) | **B사** |" in body
    assert "샘플 위스키" in check and "■ 고객사와 맞지 않은 부적합 (1건)" in check
    assert "■ 검토 필요" not in check


def test_unconfirmed_medium_match_stays_out_of_body() -> None:
    """확인 전 + 신뢰도 중간 판단은 본문에 넣지 않고 확인 목록에서 [유지]/[제외]를 안내한다."""
    items, names = _sample()
    rice = _item(items, "unfit-3")  # B사: 원산지+식품유형 일치지만 신뢰도 중간, 담당자 확인 전
    rice.selection.final_label = Label.relevant
    body, check = _both(items, names)
    assert "샘플 쌀과자" not in body
    assert "■ 고객사 판단 확인 전 · 고객사 판단 화면(/customers)에서 [유지] 또는 [제외]" in check
    assert "샘플 쌀과자 / 확인 전 후보: B사 (" in check
    assert (
        "고객사와 맞지 않은" not in check.split("샘플 쌀과자")[0]
    )  # 후보가 있으니 '맞지 않음' 아님

    rice.matches[0].final_matched = False  # 담당자 [제외] → 본문에도 후보에도 없다
    body, check = _both(items, names)
    assert "샘플 쌀과자" not in body and "확인 전 후보" not in check


def test_confirmed_and_pending_on_same_item() -> None:
    """한 건에 확정 고객사와 확인 전 후보가 같이 있으면: 본문에는 확정만, 후보는 확인 목록에."""
    items, names = _sample()
    wine = _item(items, "unfit-2")  # A사: 신뢰도 높음
    extra = wine.matches[0].model_copy(
        update={"customer_id": "C002", "confidence": Confidence.medium, "reason": "가상 후보"}
    )
    wine.matches.append(extra)
    body, check = _both(items, names)
    wine_line = next(ln for ln in body.splitlines() if "샘플 레드와인" in ln)
    assert "| **A사** |" in wine_line and "B사" not in wine_line
    assert "샘플 레드와인 / 확인 전 후보: B사 (가상 후보)" in check


def test_empty_week() -> None:
    """부적합 섹션은 늘 남기고 '해당 없음', 검사지시 섹션은 빈 글(통째로 뺀다)."""
    text = s1.render_unfit([], {}, EMPTY)
    assert text.endswith("주의가 필요합니다.\n   이번 주 해당 없음.")
    assert "getList" not in text  # 섹션 맨 위 출처 줄 없음
    assert s1.render_inspection([], {}) == ""
    assert s1.check_lines([], {}, []) == []


def test_customer_mail_has_no_customer_names_or_check_block() -> None:
    items, names = _sample()
    mine = [i for i in s1.pick(items) if "C001" in s1.matched_ids(i)]
    text = s1.render_unfit(mine, names, "", show_customers=False)
    assert "샘플 위스키" in text and "샘플 레드와인" in text
    assert "A사" not in text and "관련 화주" not in text
    assert s1.render_unfit([], names, "", show_customers=False) == ""  # 부적합 없으면 섹션 뺌
    assert s1.render_inspection(mine, names, show_customers=False) == ""


def test_bracket_uses_product_class_like_past_mails() -> None:
    """과거 메일(8·10번): 대괄호는 원문 '제품구분' — 재질(폴리프로필렌)·세부 식품유형이 아니다."""
    items, _ = _sample()
    item = s1.pick(items)[0]
    body = "제품명: 가상 텀블러\n제품구분: 기구또는용기.포장\n식품유형/품목명: 폴리프로필렌\n"
    tumbler = item.model_copy(update={"raw": item.raw.model_copy(update={"body": body})})
    assert s1.product_class(tumbler) == "기구 또는 용기·포장"
    assert s1._product(tumbler).startswith("[기구 또는 용기·포장] ")
    assert "[폴리프로필렌]" not in s1._product(tumbler)
    # 제품명은 한글만 (과거 메일: "[기구 또는 용기·포장] 에어프라이어")
    assert "(" not in s1._product(tumbler).split("] ", 1)[1]
    farm = item.model_copy(
        update={"raw": item.raw.model_copy(update={"body": "제품구분: 농.임산물\n"})}
    )
    assert s1._product(farm).startswith("[농·임산물] ")
    # 원문에 제품구분이 없으면(샘플·수동 업로드) 지금처럼 식품유형
    assert s1.product_class(item) is None


def test_unfit_intro_bold_and_underline_like_mail_10() -> None:
    """소개 문장은 과거 메일 10번 그대로: 가운데 구절이 굵게 + 밑줄 (12/5 대조)."""
    from app.b2_mail.send.mail_html import to_html

    text = s1.render_unfit([], {}, EMPTY)
    assert "유사한 **__다른 수입사 제품들의 부적합 내역__**을 안내드립니다." in text
    assert "<b><u>다른 수입사 제품들의 부적합 내역</u></b>" in to_html(text)
