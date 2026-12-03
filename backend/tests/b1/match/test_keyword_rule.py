"""B1-11 담당자 키워드(rules/keyword.py) + [키워드 추가] 팝업 저장. 고객사는 가상(A사·B사)."""

from fastapi.testclient import TestClient

from app.b1_select.match import manual_customers, service
from app.b1_select.match.customers import Customer, Keyword
from app.b1_select.match.manual_customers import ManualInput
from app.core.schema import Confidence, ExtractedInfo, MatchRule


def _c(words: list[str], food: str | None = None) -> Customer:
    kws = [Keyword(food_type=food)] if food else []
    return Customer(customer_id="M001", display_name="A사", keywords=kws, words=words)


def test_keyword_in_product_name_is_review_needed() -> None:
    info = ExtractedInfo(item_id="x", product_name_ko="옥수수 전분 1kg", food_type_raw="가공전분")
    [m] = service.judge(info, [_c(["전분"])])
    assert m.confidence == Confidence.medium and m.rule == MatchRule.food_type_only
    assert m.reason.startswith("담당자 키워드 '전분' 일치 (제품명") and "검토 필요" in m.reason


def test_keyword_in_body_and_spacing_ignored() -> None:
    info = ExtractedInfo(item_id="x", food_type_raw="과자")
    [m] = service.judge(info, [_c(["옥수수 전분"])], text="원료: 옥수수전분, 설탕")
    assert "(본문" in m.reason


def test_other_rules_win_and_short_or_missing_words_skip() -> None:
    info = ExtractedInfo(item_id="x", food_type_raw="위스키", product_name_ko="위스키")
    [m] = service.judge(info, [_c(["위스키"], food="위스키")])
    assert m.rule == MatchRule.origin_food_type  # 키워드보다 앞 규칙
    assert service.judge(ExtractedInfo(item_id="y", product_name_ko="쌀 과자"), [_c(["쌀"])]) == []
    assert service.judge(ExtractedInfo(item_id="z", product_name_ko="맥주"), [_c(["전분"])]) == []


def test_add_words_merges_into_same_customer() -> None:
    a = manual_customers.add_words(ManualInput(display_name="B사", base_id="C002", words=["전분"]))
    b = manual_customers.add_words(
        ManualInput(display_name="B사", base_id="C002", words=["전분", "옥수수"])
    )
    assert a.customer_id == b.customer_id and b.words == ["전분", "옥수수"]
    new = manual_customers.add_words(ManualInput(display_name="가상 E사", words=["녹말"]))
    assert new.customer_id != a.customer_id and new.base_id is None
    assert len(manual_customers.load()) == 2


def test_words_api(client: TestClient, auth_headers: dict[str, str]) -> None:
    url = "/api/b1/settings/customers/manual/words"
    ok = client.post(url, json={"display_name": "A사", "words": ["전분"]}, headers=auth_headers)
    assert ok.status_code == 200 and ok.json()["words"] == ["전분"]
    bad = client.post(url, json={"display_name": "A사", "words": [" "]}, headers=auth_headers)
    assert bad.status_code == 422 and "키워드" in bad.json()["detail"]
