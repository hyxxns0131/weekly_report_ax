"""B1-08 부적합 AI 선별을 고객사 판단으로 정하기, 메일 탭에는 최종 라벨 '관련'만 (12-03)."""

from fastapi.testclient import TestClient

from app.b1_select.classify.by_customer import label_from
from app.b1_select.result import clean_articles
from app.core.schema import Confidence, CustomerMatch, Label, MatchRule

CSV = (
    "부적합일자,제품명,식품유형,제조국,제조업소,위반내역,링크\n"
    "2026-11-17,테스트 위스키,위스키,영국,가상 증류소 X,메탄올 기준 초과,https://example.com/1\n"
    "2026-11-18,테스트 쿠키,과자,중국,가상 제과 Z,산가 기준 초과,https://example.com/2\n"
    "2026-11-19,테스트 카츠,즉석조리식품,일본,가상 식품 Q,세균수 초과,https://example.com/3\n"
)


def _m(conf: Confidence, final: bool | None = None, ai: bool = True) -> CustomerMatch:
    return CustomerMatch(
        item_id="x",
        customer_id="C001",
        ai_matched=ai,
        final_matched=final,
        rule=MatchRule.food_type_only,
        confidence=conf,
        reason="",
    )


def test_label_from_matches() -> None:
    assert label_from([_m(Confidence.high)])[0] == Label.relevant
    assert label_from([_m(Confidence.medium)])[0] == Label.review_needed
    assert label_from([])[0] == Label.irrelevant
    assert label_from([_m(Confidence.medium, final=True)])[0] == Label.relevant  # 담당자 추가
    assert label_from([_m(Confidence.high, final=False)])[0] == Label.irrelevant  # 담당자 제외


def test_law_in_period_accepts_text_dates() -> None:
    from datetime import date

    from app.b1_select.result import in_period
    from app.core.schema import LawChange

    law = LawChange(id="law:1", law_name="가상 고시", effective_at=date(2026, 11, 20))
    assert not in_period(law, "2026-11-23", "2026-11-29")  # 기간 밖 시행
    law.effective_at = date(2026, 11, 27)
    assert in_period(law, "2026-11-23", "2026-11-29")
    law.effective_at = None
    assert in_period(law, date(2026, 11, 23), date(2026, 11, 29))  # 모르면 넣고 확인 필요


def test_clean_articles_drops_tags() -> None:
    text = '제1조 개정\n<img src="x" >\n\n\n</img>\n부칙'
    assert clean_articles(text) == "제1조 개정\n부칙"


def _labels(client: TestClient, h: dict[str, str], run_id: int) -> dict[str, str]:
    items = client.get(f"/api/b1/runs/{run_id}/items", headers=h).json()
    return {i["raw"]["title"]: i["selection"]["ai_label"] for i in items}


def test_only_relevant_items_go_to_mail(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    client.post(
        f"/api/b1/runs/{run_id}/upload",
        json={"source": "impfood_unfit", "kind": "csv", "content": CSV},
        headers=h,
    )
    client.post(f"/api/b1/runs/{run_id}/analyze", headers=h)

    labels = {t.split()[-1]: v for t, v in _labels(client, h, run_id).items()}
    assert labels["위스키"] == "relevant"  # A사 같은 제조사
    assert labels["쿠키"] == "review_needed"  # B사 과자(베트남) ↔ 중국: 원산지 다름
    assert labels["카츠"] == "irrelevant"  # 고객사 없음

    def mail_titles() -> list[str]:
        res = client.get(f"/api/b1/runs/{run_id}/result", headers=h).json()
        return [i["raw"]["title"] for i in res["items"]]

    assert [t for t in mail_titles()] == [t for t in mail_titles() if "위스키" in t]

    # 담당자가 무관(고객사 없음) 항목을 관련으로 고치면 메일 탭에 들어간다
    items = client.get(f"/api/b1/runs/{run_id}/items", headers=h).json()
    katsu = next(i for i in items if "카츠" in i["raw"]["title"])["raw"]["id"]
    client.patch(f"/api/b1/items/{katsu}/selection", json={"final_label": "relevant"}, headers=h)
    assert any("카츠" in t for t in mail_titles())
    assert len(mail_titles()) == 2
