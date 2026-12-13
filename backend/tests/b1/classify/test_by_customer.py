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

    items = client.get(f"/api/b1/runs/{run_id}/items", headers=h).json()

    # 검토 필요가 남아 있으면 메일 탭으로 넘기지 않는다 (12-03)
    blocked = client.get(f"/api/b1/runs/{run_id}/result", headers=h)
    assert blocked.status_code == 409
    assert "검토 필요' 1건" in blocked.json()["detail"]

    # 담당자가 검토 필요를 무관으로 정하면 넘어가고, 관련만 들어간다
    cookie = next(i for i in items if "쿠키" in i["raw"]["title"])["raw"]["id"]
    client.patch(f"/api/b1/items/{cookie}/selection", json={"final_label": "irrelevant"}, headers=h)
    assert [t for t in mail_titles()] == [t for t in mail_titles() if "위스키" in t]

    # 담당자가 무관(고객사 없음) 항목을 관련으로 고치면 메일 탭에 들어간다
    katsu = next(i for i in items if "카츠" in i["raw"]["title"])["raw"]["id"]
    client.patch(f"/api/b1/items/{katsu}/selection", json={"final_label": "relevant"}, headers=h)
    assert any("카츠" in t for t in mail_titles())
    assert len(mail_titles()) == 2


def test_rejudge_applies_new_rules_without_analyze(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """예전 기준(부적합 모두 관련)으로 저장된 라벨을 화면 열 때 새 기준으로 바꾼다."""
    from app.core.storage import repo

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
    # 예전 기준 흉내: 고객사 판단 표시 없이 모두 관련
    for raw in repo.list_raw(run_id):
        sel = repo.get_selection(raw.id)
        assert sel is not None
        sel.ai_label = Label.relevant
        sel.ai_reason = "Q1 수입식품 목록 출처"
        repo.save_selection(sel, prompt_version="keyword_rules")

    res = client.post(f"/api/b1/runs/{run_id}/rejudge", headers=h).json()
    assert res["checked"] == 3 and res["changed"] == 2
    labels = {t.split()[-1]: v for t, v in _labels(client, h, run_id).items()}
    assert labels == {"위스키": "relevant", "쿠키": "review_needed", "카츠": "irrelevant"}


def test_unconfirmed_law_in_period_blocks_mail(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """기간 안 법령에 △ 고객사 후보만 있으면 409, ✔ 고객사를 정하면 넘어간다.

    12-03 KHW 요청(말없이 빠지지 않게 막기) + 12-08 사용자 결정(법령도 고객사로 판정).
    가상 샘플 A사(C001)는 위스키 키워드를 가진다.
    """
    from datetime import date

    from app.core.schema import LawChange
    from app.core.storage import repo

    h = auth_headers
    run = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()
    run_id = run["id"]
    inside = LawChange(
        id="law:t1",
        law_name="가상 고시",
        effective_at=date.fromisoformat(run["period_start"]),
        ai_summary="위스키 표시 기준 요지",
    )
    outside = LawChange(
        id="law:t2", law_name="가상 고시 2", effective_at=date(2020, 1, 1), ai_summary="요지"
    )
    repo.save_law(run_id, inside)
    repo.save_law(run_id, outside)

    blocked = client.get(f"/api/b1/runs/{run_id}/result", headers=h)
    assert blocked.status_code == 409
    assert "법령 1건 고객사 확인 전" in blocked.json()["detail"]  # 기간 밖 법령은 세지 않음

    client.put(
        f"/api/b1/runs/{run_id}/law/law:t1/customers",
        json={"customer_ids": ["C001"], "matched": True},
        headers=h,
    )
    ok = client.get(f"/api/b1/runs/{run_id}/result", headers=h)
    assert ok.status_code == 200
    assert [c["id"] for c in ok.json()["law_changes"]] == ["law:t1"]


def test_law_without_customers_goes_to_staff_summary_only(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """관련 고객사가 없는 이번 주 법령은 메일 탭을 막지 않는다 (12-08).
    12-09 사용자 결정: 담당자용 요약에는 들어가고(law_changes), 고객사 메일에서는 빠진다
    (/law/customers에 빈 목록 → b2가 어느 고객사 메일에도 넣지 않음)."""
    from datetime import date

    from app.core.schema import LawChange
    from app.core.storage import repo

    h = auth_headers
    run = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()
    law = LawChange(
        id="law:t3",
        law_name="가상 고시 3",
        effective_at=date.fromisoformat(run["period_start"]),
        ai_summary="어느 고객사 품목과도 겹치지 않는 가상 요지",
    )
    repo.save_law(run["id"], law)
    ok = client.get(f"/api/b1/runs/{run['id']}/result", headers=h)
    assert ok.status_code == 200
    assert [c["id"] for c in ok.json()["law_changes"]] == ["law:t3"]
    to_customers = client.get(f"/api/b1/runs/{run['id']}/law/customers", headers=h).json()
    assert to_customers == {"law:t3": []}

    from app.b2_mail.report.section2_law import for_customer

    kept, _ = for_customer([law], None, "C001", to_customers)
    assert kept == []  # 고객사 메일에는 안 들어감
