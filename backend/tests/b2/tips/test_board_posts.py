"""B2-07 [이번 주 게시판 글에서 고르기] (12/12 KHW). 글·제목은 모두 가상이다.

- 정책소식·뉴스레터 글만 (부적합·식약처 공고는 빼기. 법령 섹션은 법제처 법령만)
- b1 결과(관련으로 정한 글)만 쓰므로 무관은 애초에 오지 않는다
- 최근 글이 먼저
- b1이 아직 넘길 수 없으면(검토 필요 남음) 그 이유를 그대로 돌려준다
"""

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.b2_mail.input import B1Unavailable
from app.b2_mail.tips import router as tips_router
from app.core.schema import Category, Label, RawItem, SelectedItem, Selection, WeeklySelection

KST = datetime(2026, 12, 11, 9, 0)


def _item(source: str, title: str, day: date | None, category: Category) -> SelectedItem:
    rid = f"{source}:{title}"
    return SelectedItem(
        raw=RawItem(
            id=rid,
            run_id=1,
            source=source,
            title=title,
            body=f"{title} 본문",
            posted_at=day,
            url=f"https://example.com/{source}",
            collected_at=KST,
        ),
        selection=Selection(item_id=rid, ai_label=Label.relevant, ai_category=category),
    )


def _selection() -> WeeklySelection:
    return WeeklySelection(
        run_id=1,
        period_start=date(2026, 12, 5),
        period_end=date(2026, 12, 11),
        week_label="2026년 12월 2주차",
        items=[
            _item("impfood_law_policy", "가상 정책 소식", date(2026, 12, 8), Category.policy_news),
            _item("gyeongin_newsletter", "가상 뉴스레터", date(2026, 12, 10), Category.other),
            _item("impfood_unfit", "가상 부적합", date(2026, 12, 9), Category.unfit),
            _item("mfds_notice", "가상 고시 개정", date(2026, 12, 9), Category.law_change),
        ],
    )


def _run(client: TestClient, h: dict[str, str]) -> int:
    res = client.post("/api/core/runs", json={"reference_date": "2026-12-09"}, headers=h)
    return int(res.json()["id"])


def test_only_policy_and_newsletter_newest_first(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tips_router, "load_selection", lambda *_a, **_k: _selection())
    run_id = _run(client, auth_headers)
    res = client.get(f"/api/b2/runs/{run_id}/tips/board", headers=auth_headers)
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert [i["title"] for i in items] == ["가상 뉴스레터", "가상 정책 소식"]
    assert items[0]["source_name"] == "경인청 수입검사 뉴스레터"
    assert items[1]["source_name"] == "정보마루 관련법령·정책소식"
    assert items[0]["url"] == "https://example.com/gyeongin_newsletter"
    assert items[0]["body"] == "가상 뉴스레터 본문"


def test_empty_week(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    empty = _selection().model_copy(update={"items": []})
    monkeypatch.setattr(tips_router, "load_selection", lambda *_a, **_k: empty)
    run_id = _run(client, auth_headers)
    res = client.get(f"/api/b2/runs/{run_id}/tips/board", headers=auth_headers)
    assert res.status_code == 200 and res.json()["items"] == []


def test_review_left_passes_b1_reason(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def blocked(*_a: object, **_k: object) -> WeeklySelection:
        raise B1Unavailable("검토 필요 2건을 먼저 정해 주세요", status_code=409)

    monkeypatch.setattr(tips_router, "load_selection", blocked)
    run_id = _run(client, auth_headers)
    res = client.get(f"/api/b2/runs/{run_id}/tips/board", headers=auth_headers)
    assert res.status_code == 409
    assert "검토 필요" in res.json()["detail"]
