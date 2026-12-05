"""B2-07 오늘의 팁: 주제 후보, 규칙 초안, AI 초안(가짜 응답), 저장·보고서 반영 (가상 데이터만)."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b2_mail.input import SAMPLE
from app.b2_mail.report import section3_tip as s3
from app.b2_mail.tips import writer
from app.b2_mail.tips.topics import fixed_topics, week_topics
from app.core import llm
from app.core.config import get_settings
from app.core.schema import WeeklySelection


def _ws() -> WeeklySelection:
    return WeeklySelection.model_validate(json.loads(Path(SAMPLE).read_text(encoding="utf-8")))


def _run(client: TestClient, h: dict[str, str]) -> int:
    res = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h)
    run_id: int = res.json()["id"]
    return run_id


@pytest.fixture
def llm_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("LLM_ENABLED", "true")
    get_settings.cache_clear()
    yield


@pytest.fixture(autouse=True)
def _fresh_settings() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _fake(monkeypatch: pytest.MonkeyPatch, replies: list[Any]) -> list[str]:
    """call_json을 가짜로 바꾼다 (실제 AI 호출 없음). 부른 횟수를 돌려준다."""
    calls: list[str] = []

    def fake(system: str, user: str, prompt_version: str, max_tokens: int = 1500) -> Any:
        calls.append(user)
        r = replies[min(len(calls) - 1, len(replies) - 1)]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(llm, "call_json", fake)
    return calls


# ------------------------------------------------------------ 주제 후보


def test_fixed_topics_have_basis_and_link() -> None:
    topics = fixed_topics()
    assert [t.id for t in topics] == [
        "same_vessel",
        "japan_radiation",
        "labeling_claims",
        "documents",
        "plant_quarantine",  # 12/5: 과거 메일 팁 주제 6개
        "first_import_exemption",
        "tar_color",
        "hygiene_training",
        "food_contact_scope",
        "inspection_lab_time",
    ]
    for t in topics:
        joined = "\n".join(t.basis)
        assert s3.has_basis(joined)
        assert "최신본 확인 필요" in joined  # 기억에 의존한 근거 표시 (AGENTS.md 0-6)


def test_week_topics_from_sample() -> None:
    topics = week_topics(_ws())
    titles = [t.title for t in topics]
    # 가상 샘플: 부적합 3건(식품유형이 모두 달라 1건씩) → 상위 2개 + 검사지시 1건
    assert len([t for t in topics if t.id.startswith("week_unfit_")]) == 2
    assert any(t.startswith("통관단계 검사지시:") for t in titles)
    first = topics[0]
    assert first.kind == "week"
    assert first.basis[0].startswith("출처: 수입식품정보마루")
    assert any("example.com/sample/unfit" in b for b in first.basis)  # 원문 링크
    assert "부적합 1건" in first.facts[0]


def test_week_topic_links_not_repeated() -> None:
    """같은 목록 주소가 항목마다 들어와도 근거 링크는 한 번만.

    출처 줄에 이미 있는 주소는 다시 붙이지 않는다.
    """
    from app.b2_mail.tips.topics import _unique_links

    src = (
        "출처: 수입식품정보마루 → 수입식품부적합 목록 https://impfood.mfds.go.kr/CFCEE01F01/getList"
    )
    listed = "https://impfood.mfds.go.kr/CFCEE01F01/getList"
    assert _unique_links([listed] * 5, src) == []
    assert _unique_links(
        ["https://a.example/1", "https://a.example/1", None, "https://a.example/2"], src
    ) == [
        "https://a.example/1",
        "https://a.example/2",
    ]


def test_week_topics_never_carry_customer_info() -> None:
    for t in week_topics(_ws()):
        text = json.dumps(t.model_dump(), ensure_ascii=False)
        for word in ("C001", "C002", "A사", "B사"):
            assert word not in text


# ------------------------------------------------------------ 규칙 초안 (AI 꺼짐)


def test_rule_draft_when_llm_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "false")
    calls = _fake(monkeypatch, [{}])
    d = writer.ai_draft(fixed_topics()[2])
    assert calls == []  # AI를 부르지 않는다
    assert d.by_ai is False
    assert "AI가 꺼져" in d.warnings[0]
    lines = d.text.splitlines()
    assert lines[0] == "Natural·유기농·Gluten Free 표시 조건"
    assert lines[1].startswith("1) (담당자 작성")
    assert writer.has_placeholder(d.text)  # 빈 칸이 남아 있으면 저장을 막는다


def test_rule_draft_for_week_topic_uses_facts_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "false")
    topic = week_topics(_ws())[0]
    d = writer.ai_draft(topic)
    assert not writer.has_placeholder(d.text)
    assert "1) 부적합 1건" in d.text
    assert s3.has_basis(d.text)  # 바로 저장해도 근거 검사를 통과한다


# ------------------------------------------------------------ AI 초안 (가짜 응답)

GOOD_AI = {
    "title": "Gluten Free 표시는 증빙이 있어야 합니다",
    "points": [
        "1) 증빙 서류가 없으면 해당 문구를 가려야 합니다.",
        "수입 전에 표시사항을 확인해 주세요.",
    ],
    "notes": ["# 증빙 서류는 한 번 받으면 다시 쓸 수 있는지 확인이 필요합니다."],
    "closing": "신규 제품 수입 시 참고 부탁드립니다.",
}


def test_ai_draft_shape_and_basis(monkeypatch: pytest.MonkeyPatch, llm_on: None) -> None:
    _fake(monkeypatch, [GOOD_AI])
    topic = fixed_topics()[2]
    d = writer.ai_draft(topic)
    assert d.by_ai is True and d.prompt_version == "tips.v2"
    lines = d.text.splitlines()
    assert lines[0] == GOOD_AI["title"]
    assert (
        lines[1] == "1) 증빙 서류가 없으면 해당 문구를 가려야 합니다."
    )  # AI가 붙인 번호는 지우고 다시 붙인다
    assert lines[2].startswith("2) ")
    assert lines[3].startswith("# 증빙 서류는")
    assert lines[-len(topic.basis) :] == topic.basis  # 근거 줄은 설정 값 그대로
    assert "고정 주제는 AI가" in d.warnings[0]
    assert s3.has_basis(d.text)


def test_ai_numbers_not_in_source_are_flagged(
    monkeypatch: pytest.MonkeyPatch, llm_on: None
) -> None:
    reply = {**GOOD_AI, "points": ["글루텐 함량이 20mg/kg 이하여야 합니다."]}
    _fake(monkeypatch, [reply])
    d = writer.ai_draft(fixed_topics()[2])
    assert "20mg/kg 이하여야 합니다. (확인 필요)" in d.text
    assert any("20" in w for w in d.warnings)


def test_ai_numbers_from_facts_are_kept(monkeypatch: pytest.MonkeyPatch, llm_on: None) -> None:
    topic = week_topics(_ws())[0]  # 사실: "부적합 1건 ..."
    _fake(monkeypatch, [{**GOOD_AI, "points": ["이번 주 부적합은 1건입니다."]}])
    d = writer.ai_draft(topic)
    assert "(확인 필요)" not in d.text.splitlines()[1]
    assert d.warnings == []


def test_ai_bad_format_retries_once_then_rule(
    monkeypatch: pytest.MonkeyPatch, llm_on: None
) -> None:
    calls = _fake(monkeypatch, [{"title": ""}, {"points": []}, GOOD_AI])
    d = writer.ai_draft(fixed_topics()[0])
    assert len(calls) == 2  # 처음 + 1번 재시도까지만
    assert d.by_ai is False
    assert "AI 결과 형식 오류" in d.warnings[0]


def test_ai_retry_success(monkeypatch: pytest.MonkeyPatch, llm_on: None) -> None:
    calls = _fake(monkeypatch, [{"title": ""}, GOOD_AI])
    d = writer.ai_draft(fixed_topics()[0])
    assert len(calls) == 2 and d.by_ai is True


def test_ai_error_falls_back_to_rule(monkeypatch: pytest.MonkeyPatch, llm_on: None) -> None:
    _fake(monkeypatch, [llm.AiError("AI 키나 모델이 설정되지 않았습니다")])
    d = writer.ai_draft(fixed_topics()[0])
    assert d.by_ai is False
    assert "AI 키나 모델" in d.warnings[0]


def test_ai_input_has_no_customer_info(monkeypatch: pytest.MonkeyPatch, llm_on: None) -> None:
    calls = _fake(monkeypatch, [GOOD_AI])
    for t in week_topics(_ws()):
        writer.ai_draft(t)
    for user in calls:
        for word in ("C001", "C002", "A사", "B사"):
            assert word not in user


# ------------------------------------------------------------ API: 주제 → 초안 → 저장 → 보고서


def test_api_topics_draft_save_report(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    run_id = _run(client, h)
    res = client.get(f"/api/b2/runs/{run_id}/tips/topics?source=sample", headers=h).json()
    assert res["week_error"] is None
    fixed_ids = [t.id for t in fixed_topics()]
    assert res["suggested_id"] in fixed_ids  # 고정 주제 먼저 (12/5)
    ids = [t["id"] for t in res["topics"]]
    assert ids[: len(fixed_ids)] == fixed_ids and "week_unfit_1" in ids  # 이번 주 주제도 남음

    d = client.post(
        f"/api/b2/runs/{run_id}/tips/draft?source=sample",
        json={"topic_id": "week_unfit_1"},
        headers=h,
    ).json()
    assert d["by_ai"] is False  # 테스트는 LLM_ENABLED=false

    edited = d["text"].replace("참고 부탁드립니다.", "참고 부탁드립니다. (가상 수정)")
    assert (
        client.put(f"/api/b2/runs/{run_id}/tip", json={"tip": edited}, headers=h).status_code == 200
    )
    assert client.get(f"/api/b2/runs/{run_id}/tip", headers=h).json()["tip"] == edited

    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h).json()
    section3 = rep["text"].split("4. 주간 검역 정보 안내")[-1]  # 부적합·검사지시·법령 다음
    assert "(가상 수정)" in section3
    assert "출처: 수입식품정보마루" in section3

    drafts = client.post(f"/api/b2/runs/{run_id}/drafts?source=sample", headers=h)
    assert drafts.status_code == 200  # 담당자용·고객사별 초안에도 같은 섹션 3
    assert drafts.json() and all("(가상 수정)" in x["ai_body"] for x in drafts.json())


def test_api_rejects_placeholder(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    run_id = _run(client, h)
    d = client.post(
        f"/api/b2/runs/{run_id}/tips/draft?source=sample",
        json={"topic_id": "same_vessel"},
        headers=h,
    ).json()
    res = client.put(f"/api/b2/runs/{run_id}/tip", json={"tip": d["text"]}, headers=h)
    assert res.status_code == 422
    assert client.get(f"/api/b2/runs/{run_id}/tip", headers=h).json()["tip"] is None


def test_api_unknown_topic(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    run_id = _run(client, h)
    res = client.post(
        f"/api/b2/runs/{run_id}/tips/draft?source=sample", json={"topic_id": "nope"}, headers=h
    )
    assert res.status_code == 404


def test_api_topics_without_b1_gives_fixed_only(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.b2_mail.tips import router as tips_router

    def boom(*_: Any) -> Any:
        raise tips_router.B1Unavailable("b1 결과를 읽지 못했습니다 (가상)")

    monkeypatch.setattr(tips_router, "load_selection", boom)
    h = auth_headers
    run_id = _run(client, h)
    res = client.get(f"/api/b2/runs/{run_id}/tips/topics", headers=h).json()
    assert res["week_error"]
    assert [t["kind"] for t in res["topics"]] == ["fixed"] * 10
    assert res["suggested_id"] in [t["id"] for t in res["topics"]]


def test_suggest_fixed_first_then_week() -> None:
    """12/5: 과거 메일 팁은 모두 일반 지식 → 부적합이 있는 주에도 고정 주제를 돌아가며 추천."""
    from app.b2_mail.tips.router import suggest

    week, fixed = week_topics(_ws()), fixed_topics()
    assert week  # 이번 주 부적합 주제가 있어도
    assert suggest(7, week, fixed) == suggest(7, [], fixed)  # 고정 주제를 고른다
    # 고정 주제 10개를 주 번호 순서로 돌아가며 (11번째 실행은 다시 처음)
    ids = [t.id for t in fixed]
    assert [suggest(n, week, fixed) for n in range(1, 12)] == [*ids, ids[0]]
    assert suggest(5, week, fixed) == "plant_quarantine"
    assert suggest(1, week, []) == "week_unfit_1"  # 고정 주제가 없을 때만 이번 주 주제
    assert suggest(1, [], []) is None


def test_suggest_same_week_same_topic(client: TestClient, auth_headers: dict[str, str]) -> None:
    """#105 리뷰: 같은 주에 실행을 다시 만들어도 추천 주제는 같고, 다음 주는 다음 주제."""
    h = auth_headers

    def suggested(ref: str) -> str:
        rid = client.post("/api/core/runs", json={"reference_date": ref}, headers=h).json()["id"]
        res = client.get(f"/api/b2/runs/{rid}/tips/topics?source=sample", headers=h).json()
        return str(res["suggested_id"])

    ids = [t.id for t in fixed_topics()]
    first = suggested("2026-11-25")
    assert suggested("2026-11-26") == first  # 같은 보고 주, 실행 번호만 다름
    assert suggested("2026-12-02") == ids[(ids.index(first) + 1) % len(ids)]  # 다음 주


def test_no_tip_week_drops_tip_section(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    run_id = _run(client, h)
    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h).json()
    assert "주간 검역 정보 안내" not in rep["text"]  # 팁이 없는 주는 섹션을 뺀다 (과거 메일 8번)
    assert "검역 정보 섹션을 메일에서 뺐어요" in rep["check"]


def test_prefill_draft_never_calls_ai(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    llm_on: None,
) -> None:
    """화면이 열릴 때 미리 채우는 초안(use_ai=false)은 AI가 켜져 있어도 부르지 않는다."""
    calls = _fake(monkeypatch, [GOOD_AI])
    h = auth_headers
    run_id = _run(client, h)
    d = client.post(
        f"/api/b2/runs/{run_id}/tips/draft?source=sample",
        json={"topic_id": "week_unfit_1", "use_ai": False},
        headers=h,
    ).json()
    assert calls == [] and d["by_ai"] is False and d["warnings"] == []


def test_saved_tip_remembers_topic(client: TestClient, auth_headers: dict[str, str]) -> None:
    """팁을 저장할 때 주제도 기억한다: 보고서를 다시 조립해도 남고, 팁을 빼면 같이 지운다."""
    h = auth_headers
    run_id = _run(client, h)
    d = client.post(
        f"/api/b2/runs/{run_id}/tips/draft?source=sample",
        json={"topic_id": "week_unfit_1", "use_ai": False},
        headers=h,
    ).json()
    put = client.put(
        f"/api/b2/runs/{run_id}/tip", json={"tip": d["text"], "topic_id": "week_unfit_1"}, headers=h
    )
    assert put.status_code == 200, put.text
    assert put.json()["topic_id"] == "week_unfit_1"
    client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h)
    got = client.get(f"/api/b2/runs/{run_id}/tip", headers=h).json()
    assert got["topic_id"] == "week_unfit_1" and got["tip"] == d["text"]

    client.put(
        f"/api/b2/runs/{run_id}/tip", json={"tip": None, "topic_id": "week_unfit_1"}, headers=h
    )
    assert client.get(f"/api/b2/runs/{run_id}/tip", headers=h).json()["topic_id"] is None


def test_v2_prompt_persona_and_rules() -> None:
    """팁 v2: 관세법인 검역 담당자 페르소나, 식약처·제조사 관점 금지, 숫자는 원문만 (2차 미팅)."""
    from app.b2_mail.tips.topics import config

    assert config()["prompt"] == "tips.v2"
    text = writer._prompt("tips.v2")
    assert "관세법인 SAMC 통관검역팀" in text
    banned = ("위생 관리에 더욱 신경", "세심한 검사가 요구")  # 쓰지 말라고 적어 둔 말
    for must in (*banned, "이번 주 원문 사실", "확인이 필요합니다"):
        assert must in text
    # 근거 없는 결과(반려·비용)를 짐작하지 않고, 알려 주는 말투 (12/5 첫 결과 보고 다듬음)
    rules = ("결과를 짐작해 쓰지 않는다", "지시하지 않는다", "반드시 빈 목록")
    for must in (*rules, "notes에 다시 쓰지 않는다"):
        assert must in text
    # JSON 모양은 v1과 같아야 writer.AiTip이 그대로 읽는다
    assert '{"title": "한 줄 제목", "points": ["문장", "문장"]' in text
    assert writer._prompt("tips.v1")  # v1은 지우지 않고 둔다


def test_v2_user_message_has_only_given_facts(
    monkeypatch: pytest.MonkeyPatch, llm_on: None
) -> None:
    """v2 프롬프트로 불러도 AI에게 가는 자료는 주제·안내할 내용·이번 주 원문 사실뿐이다."""
    calls = _fake(monkeypatch, [GOOD_AI])
    topic = fixed_topics()[2]
    writer.ai_draft(topic)
    assert calls and calls[0].startswith(f"주제: {topic.title}\n")
    assert "이번 주 원문 사실:" in calls[0]
