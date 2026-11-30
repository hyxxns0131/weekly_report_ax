"""B1-10 식품유형·기구 재질 상하위 (I2510 표). 네트워크 없이 저장된 표만 쓴다."""

import json

from app.b1_select.food_type import i2510
from app.b1_select.food_type.hierarchy import ancestors, common_group, parent_of
from app.b1_select.match.customers import Customer, Keyword
from app.b1_select.match.service import judge
from app.core.schema import Confidence, ExtractedInfo, MatchRule


def test_food_and_material_ancestors() -> None:
    assert "주류" in ancestors("위스키")
    assert "갑각류" in ancestors("새우")
    assert parent_of("폴리프로필렌") == "올레핀계"  # 기구 재질도 같은 표
    # 너무 넓은 분류(1·2단계)와 "기타…"는 상위로 쓰지 않는다
    assert not {"가공식품", "수산물", "합성수지제", "기구 및 용기포장"} & set(ancestors("위스키"))
    assert "기타" not in ancestors("불소수지")


def test_common_group() -> None:
    assert common_group("상어냉동", "상어") == "상어"  # 한쪽이 상위
    assert common_group("위스키", "과실주") == "주류"  # 같은 상위 공유
    assert common_group("위스키", "위스키") is None  # 같은 이름은 3번 규칙
    assert common_group("위스키", "폴리프로필렌") is None
    assert common_group("냉동새우", "냉동연어") == "수산물"  # 데모 표가 먼저


def test_rule4_uses_i2510() -> None:
    c = Customer(
        customer_id="C9",
        display_name="가상사",
        keywords=[Keyword(origin_country="노르웨이", food_type="상어")],
    )
    info = ExtractedInfo(item_id="x", origin_country="노르웨이", food_type_std="상어냉동")
    [m] = judge(info, [c])
    assert (m.rule, m.confidence) == (MatchRule.food_type_parent, Confidence.medium)
    assert "상위 분류 '상어'" in m.reason
    # 원산지가 다르면 상위 분류만으로는 잡지 않는다
    other = ExtractedInfo(item_id="y", origin_country="칠레", food_type_std="상어냉동")
    assert judge(other, [c]) == []


def test_to_table_and_dumps() -> None:
    rows = [
        {"PRDLST_CD": "F0", "KOR_NM": "기구", "HRNK_PRDLST_CD": "F0", "LV": "1", "USE_YN": "Y"},
        {"PRDLST_CD": "F1", "KOR_NM": "가상재질", "HRNK_PRDLST_CD": "F0", "LV": "2", "USE_YN": "Y"},
        {"PRDLST_CD": "F2", "KOR_NM": "옛재질", "HRNK_PRDLST_CD": "F0", "LV": "2", "USE_YN": "N"},
    ]
    table = i2510.to_table(rows)
    assert table == {"F0": ["기구", "", "1"], "F1": ["가상재질", "F0", "2"]}
    text = i2510.dumps({"_note": "x", "types": table})
    assert json.loads(text)["types"] == table
    lines = [line.strip().rstrip(",") for line in text.splitlines()]
    assert '"F1": ["가상재질", "F0", "2"]' in lines  # 코드 1개 = 1줄
