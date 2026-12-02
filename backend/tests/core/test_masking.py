"""C-03 고객사명 가리기. 가상 이름(A사·B사)만 쓴다."""

from app.core import masking

NAMES = {
    "C001": ["A사", "A Corp"],
    "C002": "A사 물산",  # 짧은 이름(A사)을 품은 긴 이름
    "C003": "B사",
}


def test_mask_replaces_names_with_ids() -> None:
    text = "A사와 B사가 같은 제조사 제품을 수입했다. A CORP 담당자 확인."
    out = masking.mask(text, NAMES)
    assert out == "[C001]와 [C003]가 같은 제조사 제품을 수입했다. [C001] 담당자 확인."
    assert masking.leaked(out, NAMES) == []


def test_longer_name_first() -> None:
    assert masking.mask("A사 물산 안내", NAMES) == "[C002] 안내"


def test_unmask_restores_first_alias_and_keeps_unknown() -> None:
    assert masking.unmask("[C001]·[C002]·[C999]", NAMES) == "A사·A사 물산·[C999]"


def test_round_trip_data() -> None:
    data = {"reason": "B사 키워드 일치", "list": ["A사", 3], "n": 1}
    masked = masking.mask_data(data, NAMES)
    assert masked == {"reason": "[C003] 키워드 일치", "list": ["[C001]", 3], "n": 1}
    assert masking.unmask_data(masked, NAMES) == data
    assert data["reason"] == "B사 키워드 일치"  # 원본은 그대로


def test_empty_inputs() -> None:
    assert masking.mask("", NAMES) == ""
    assert masking.mask("A사", {}) == "A사"
    assert masking.mask("A사", {"C001": ["", "  "]}) == "A사"
    assert masking.leaked("A사 안내", NAMES) == ["C001"]
