"""12-12 KHS 확인: 자동 탭 ai_review가 정한 값은 다시 판단(화면 열 때 rejudge·다시 분석)해도 남긴다.
담당자가 직접 바꾼 값(final_*)이 가장 우선이다. 고객사는 가상 샘플(A사 C001, B사 C002 …)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b1_select.classify.by_customer import relabel
from app.core import llm
from app.core.auto_report import ai_review
from app.core.schema import Confidence, CustomerMatch, Label, MatchRule
from app.core.storage import repo
from tests.b1.match.test_safety_1209 import _item, _run


def _candidate(item_id: str, cid: str = "C002") -> None:
    """규칙 △ 후보 하나를 만든다 (식품유형만 일치)."""
    repo.save_match(
        CustomerMatch(
            item_id=item_id,
            customer_id=cid,
            ai_matched=True,
            rule=MatchRule.food_type_only,
            confidence=Confidence.medium,
            reason="식품유형만 일치 · 검토 필요",
        )
    )
    relabel(item_id)


def _ai_says(monkeypatch: pytest.MonkeyPatch, related: bool, label: str = "irrelevant") -> None:
    def call_json(system: str, user: str, prompt_version: str, **_: Any) -> dict[str, Any]:
        return {
            "label": label,
            "reason": "AI가 정함",
            "customers": [{"customer_id": "C002", "related": related, "reason": "AI 근거"}],
        }

    monkeypatch.setattr(llm, "call_json", call_json)


def _row(item_id: str, cid: str = "C002") -> CustomerMatch | None:
    return next((m for m in repo.list_matches_for_item(item_id) if m.customer_id == cid), None)


def _label(item_id: str) -> Label:
    sel = repo.get_selection(item_id)
    assert sel is not None
    return sel.final_label or sel.ai_label


def test_rejudge_keeps_ai_review_match(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """ai_review가 △를 무관으로 정한 뒤 화면을 열어도(rejudge) 무관 그대로, 카드도 그대로."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    _candidate(katsu)
    assert _label(katsu) == Label.review_needed
    _ai_says(monkeypatch, related=False)
    ai_review.review(run_id)
    after_ai = _label(katsu)
    m = _row(katsu)
    assert m is not None and not m.ai_matched and ai_review.AI_MARK in m.reason

    client.post(f"/api/b1/runs/{run_id}/rejudge", headers=auth_headers)
    m = _row(katsu)
    assert m is not None and not m.ai_matched and ai_review.AI_MARK in m.reason
    assert _label(katsu) == after_ai != Label.review_needed


def test_analyze_again_keeps_ai_review_match(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """다시 분석해도 ai_review가 '관련'으로 정한 고객사가 남는다."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    _candidate(katsu)
    _ai_says(monkeypatch, related=True, label="relevant")
    ai_review.review(run_id)
    client.post(f"/api/b1/runs/{run_id}/analyze", headers=auth_headers)
    m = _row(katsu)
    assert m is not None and m.ai_matched and m.confidence == Confidence.high
    assert _label(katsu) == Label.relevant


def test_staff_value_beats_ai_review(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """담당자가 바꾼 값이 가장 우선: ai_review가 무관으로 정해도 담당자가 ✔하면 ✔."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    _candidate(katsu)
    _ai_says(monkeypatch, related=False)
    ai_review.review(run_id)
    client.patch(
        f"/api/b1/matches/{katsu}/C002", json={"final_matched": True}, headers=auth_headers
    )
    client.post(f"/api/b1/runs/{run_id}/rejudge", headers=auth_headers)
    m = _row(katsu)
    assert m is not None and m.final_matched is True


def test_rule_review_label_keeps_ai_review_label(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """고객사 후보 없이 규칙이 '검토 필요'로 둔 글: ai_review가 정한 라벨은 다시 분석해도 남는다."""
    from app.b1_select.classify import service as classify_service

    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    sel = repo.get_selection(katsu)
    assert sel is not None
    sel.ai_label = Label.irrelevant
    sel.ai_reason = f"Q4 판단 근거 부족{ai_review.AI_MARK}수입식품과 무관)"
    repo.save_selection(sel)
    raw = repo.get_raw(katsu)
    assert raw is not None
    monkeypatch.setattr(
        classify_service.keyword_rules,
        "classify",
        lambda title, body, source=None: (Label.review_needed, sel.ai_category, "Q4", ""),
    )
    got = classify_service.classify_item(katsu, raw.title, raw.body)
    assert got.ai_label == Label.irrelevant and ai_review.AI_MARK in got.ai_reason
    # 규칙이 분명히 정하면(관련) 규칙을 따른다
    monkeypatch.setattr(
        classify_service.keyword_rules,
        "classify",
        lambda title, body, source=None: (Label.relevant, sel.ai_category, "Q1", ""),
    )
    got = classify_service.classify_item(katsu, raw.title, raw.body)
    assert got.ai_label == Label.relevant
