"""B1-11 AI 교차검증 (12-12). 실제 AI를 부르지 않고 core/llm.call_json을 가짜로 바꾼다.
고객사는 가상 샘플(A사 C001, B사 C002 …)."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b1_select.match.cross_check import service, store
from app.core import llm
from app.core.schema import Confidence, CustomerMatch, Label, MatchRule
from app.core.storage import repo
from tests.b1.match.test_safety_1209 import _item, _run

Decide = Callable[[str, str, str, bool], bool]  # (회사, 제목, 고객사, 재질문?) → 관련?


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[dict[str, Any]]:
    monkeypatch.setattr(store, "log_path", lambda: tmp_path / "b1_cross_check.json")
    return []


def _fake(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[dict[str, Any]],
    decide: Decide,
    fail: str | None = None,
    drop_first: bool = False,
    quote: str = "",
) -> None:
    """가짜 AI로 바꾸고 교차검증을 켠다 (그 전 분석에서는 AI가 꺼져 있어 교차검증이 돌지 않음)."""
    monkeypatch.setattr(service, "off_reason", lambda: "")

    def call_json(
        system: str,
        user: str,
        prompt_version: str,
        max_tokens: int = 1500,
        files: object = None,
        provider: str | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        data = json.loads(user)
        reask = "other_answer" in data
        calls.append({"provider": provider, "reask": reask, "temperature": temperature})
        if provider == fail:
            raise llm.AiError("AI 서버에 접속하지 못했습니다")
        title = data["item"]["title"]
        ids = [c["customer_id"] for c in data["customers"]]
        return {
            "is_target": True,
            "target_reason": "수입식품 부적합",
            "customers": [
                {
                    "customer_id": i,
                    "related": decide(provider or "", title, i, reask),
                    "reason": f"{provider} 판단",
                    "evidence_quote": quote,
                }
                for i in ids
                if not (provider == "openai" and drop_first and i == ids[0])
            ],
        }

    monkeypatch.setattr(llm, "call_json", call_json)


def _row(item_id: str, cid: str) -> CustomerMatch | None:
    return next((m for m in repo.list_matches_for_item(item_id) if m.customer_id == cid), None)


def _label(item_id: str) -> Label:
    sel = repo.get_selection(item_id)
    assert sel is not None
    return sel.final_label or sel.ai_label


def test_both_related_adds_candidate(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """두 AI가 처음부터 '관련' → 규칙이 못 찾은 고객사가 △ 후보로 생기고 카드는 검토 필요."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    assert _row(katsu, "C002") is None
    _fake(monkeypatch, calls, lambda p, t, c, r: "카츠" in t and c == "C002")
    res = service.run(run_id)
    m = _row(katsu, "C002")
    assert m is not None and m.ai_matched and m.final_matched is None
    assert m.confidence == Confidence.medium and m.reason.startswith("AI 교차검증: 두 AI 관련")
    assert _label(katsu) == Label.review_needed
    assert res.added >= 1 and res.failed == 0
    assert not any(c["reask"] for c in calls)  # 같으면 재질문 안 함
    assert all(c["temperature"] == 0 for c in calls)


def test_split_after_reask_stays_candidate(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """답이 다르면 한 번만 재질문하고, 그래도 다르면 '의견 갈림' △ 후보로 둔다."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    _fake(monkeypatch, calls, lambda p, t, c, r: p == "openai" and "카츠" in t and c == "C002")
    res = service.run(run_id)
    m = _row(katsu, "C002")
    assert m is not None and m.ai_matched and "의견 갈림" in m.reason
    assert "OpenAI: 관련" in m.reason and "Claude: 무관" in m.reason
    assert res.split >= 1
    reasks = [c for c in calls if c["reask"]]
    assert {c["provider"] for c in reasks} == {"openai", "claude"}
    assert len(reasks) == 2  # 카츠 한 건만, 두 회사 한 번씩


def test_reask_can_settle(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """재질문 뒤 둘 다 '관련'이 되면 일치(재질문 뒤)로 센다."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")

    def decide(p: str, t: str, c: str, r: bool) -> bool:
        return "카츠" in t and c == "C002" and (p == "openai" or r)

    _fake(monkeypatch, calls, decide)
    res = service.run(run_id)
    m = _row(katsu, "C002")
    assert m is not None and "두 AI 관련" in m.reason
    assert res.agreed_after_reask == 1 and res.split == 0


def test_one_side_failure_changes_nothing(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """한쪽이 실패하면 같다고 치지 않는다: '확인 못 함', 고객사 판단은 그대로."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    before = repo.list_matches_for_item(katsu)
    _fake(monkeypatch, calls, lambda p, t, c, r: True, fail="claude")
    res = service.run(run_id)
    assert repo.list_matches_for_item(katsu) == before
    assert res.failed == res.items > 0 and res.added == 0
    out = next(o for o in res.outcomes if o.item_id == katsu)
    assert out.target == "failed" and any("Claude" in e for e in out.errors)
    # 접속 실패는 최대 2번 더 부른다 (정보 1건당 Claude 3번)
    assert sum(c["provider"] == "claude" for c in calls) == 3 * res.items


def test_format_error_retries_once_then_fails(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """보낸 고객사를 빼먹은 답은 형식 오류: 1번만 다시 묻고 또 틀리면 '확인 못 함'."""
    run_id = _run(client, auth_headers)
    _fake(monkeypatch, calls, lambda p, t, c, r: False, drop_first=True)
    res = service.run(run_id)
    assert res.failed == res.items > 0
    assert sum(c["provider"] == "openai" for c in calls) == 2 * res.items
    assert all("형식 오류" in e for o in res.outcomes for e in o.errors if "OpenAI" in e)


def test_both_unrelated_lowers_rule_candidate(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """규칙 △ 후보를 두 AI가 모두 '무관'이라고 하면 무관으로 내린다 (근거는 남김)."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    repo.save_match(
        CustomerMatch(
            item_id=katsu,
            customer_id="C002",
            ai_matched=True,
            rule=MatchRule.food_type_only,
            confidence=Confidence.medium,
            reason="식품유형만 일치",
        )
    )
    _fake(monkeypatch, calls, lambda p, t, c, r: False)
    res = service.run(run_id)
    m = _row(katsu, "C002")
    assert m is not None and not m.ai_matched
    assert m.reason.startswith("식품유형만 일치 · AI 교차검증: 두 AI 무관")
    assert res.lowered >= 1


def test_sure_and_staff_pairs_are_not_sent(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """✔ 확정(규칙 high·담당자 ✔/✖) 고객사는 AI에 보내지 않고, 담당자 값은 바뀌지 않는다."""
    run_id = _run(client, auth_headers)
    whisky = _item(client, auth_headers, run_id, "위스키")
    katsu = _item(client, auth_headers, run_id, "카츠")
    high = _row(whisky, "C001")
    assert high is not None and high.confidence == Confidence.high
    client.patch(
        f"/api/b1/matches/{katsu}/C002", json={"final_matched": False}, headers=auth_headers
    )
    sent: dict[str, list[str]] = {}
    real = service.ask.ask_both

    def spy(data: dict[str, Any], *a: Any) -> Any:
        sent[data["item"]["title"]] = [c["customer_id"] for c in data["customers"]]
        return real(data, *a)

    monkeypatch.setattr(service.ask, "ask_both", spy)
    _fake(monkeypatch, calls, lambda p, t, c, r: True)
    service.run(run_id)
    assert "C001" not in next(v for k, v in sent.items() if "위스키" in k)
    katsu_sent = next((v for k, v in sent.items() if "카츠" in k), [])
    assert "C002" not in katsu_sent
    m = _row(katsu, "C002")
    assert m is not None and m.final_matched is False


def test_quote_not_in_source_warns(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """근거 인용이 원문에 없으면 답은 쓰되 경고를 남긴다."""
    run_id = _run(client, auth_headers)
    _fake(monkeypatch, calls, lambda p, t, c, r: False, quote="원문에 없는 문장")
    res = service.run(run_id)
    assert any("근거 인용이 원문에 없음" in w for o in res.outcomes for w in o.warnings)


def test_off_when_one_key_missing(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """두 회사 키가 모두 있어야 한다. 하나라도 없으면 전체를 끄고 AI를 부르지 않는다."""
    monkeypatch.setenv("LLM_ENABLED", "true")
    from app.core.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setattr(llm, "key_set", lambda p: p == "openai")
    called: list[str] = []
    monkeypatch.setattr(llm, "call_json", lambda *a, **k: called.append("x"))
    run_id = _run(client, auth_headers)
    res = client.post(f"/api/b1/runs/{run_id}/cross-check", headers=auth_headers).json()
    assert res["ok"] is False and "Claude 키가 없어" in res["message"]
    assert called == []
    info = client.get(f"/api/b1/runs/{run_id}/cross-check", headers=auth_headers).json()
    assert "Claude" in info["off_reason"]


def test_endpoint_saves_raw_answers(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """API로 돌리면 두 AI 원래 답이 기록에 남고 GET으로 읽힌다."""
    run_id = _run(client, auth_headers)
    _fake(monkeypatch, calls, lambda p, t, c, r: False)
    res = client.post(f"/api/b1/runs/{run_id}/cross-check", headers=auth_headers).json()
    assert res["items"] > 0
    records = client.get(f"/api/b1/runs/{run_id}/cross-check", headers=auth_headers).json()[
        "records"
    ]
    one = next(iter(records.values()))
    assert set(one["first"]) == {"openai", "claude"} and one["reask"] is None
    assert one["prompt_version"] == "match_assist.v1"


def test_analyze_runs_cross_check_right_after_rules(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """[분석](자동 수집·자동 생성 탭도 같은 길)이 규칙 판단 바로 다음에 교차검증을 돈다."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    _fake(monkeypatch, calls, lambda p, t, c, r: "카츠" in t and c == "C002")
    res = client.post(f"/api/b1/runs/{run_id}/analyze", headers=auth_headers).json()
    assert "AI 교차검증" in res["cross_check"] and calls
    m = _row(katsu, "C002")
    assert m is not None and "두 AI 관련" in m.reason
    assert res["review_needed"] >= 1  # 개수는 교차검증 뒤 라벨로 센다


def test_rejudge_replays_without_calling_ai(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """화면을 열 때 도는 규칙 다시 판단은 AI 후보를 지우지만, 저장한 답을 AI 없이 다시 붙인다."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    _fake(monkeypatch, calls, lambda p, t, c, r: "카츠" in t and c == "C002")
    service.run(run_id)
    n = len(calls)
    client.post(f"/api/b1/runs/{run_id}/rejudge", headers=auth_headers)
    assert len(calls) == n  # AI를 다시 부르지 않음
    m = _row(katsu, "C002")
    assert m is not None and m.ai_matched and "두 AI 관련" in m.reason
    assert _label(katsu) == Label.review_needed


def test_edit_extracted_asks_again_for_that_item(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch, calls: list
) -> None:
    """추출 칸을 고치면 입력이 바뀌므로 그 정보만 다시 묻는다."""
    run_id = _run(client, auth_headers)
    katsu = _item(client, auth_headers, run_id, "카츠")
    _fake(monkeypatch, calls, lambda p, t, c, r: False)
    client.patch(
        f"/api/b1/items/{katsu}/extracted", json={"maker": "가상 식품 R"}, headers=auth_headers
    )
    assert calls and len(calls) == 2  # 카츠 한 건, 두 회사 한 번씩 (같은 답이라 재질문 없음)
