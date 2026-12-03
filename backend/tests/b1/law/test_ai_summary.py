"""B1-13 법령·식약처 공문 AI 요약 (12-03): LLM 결과 검증·발췌 대체·숫자 경고·고객사명 가리기."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b1_select.law import ai_summary
from app.core import llm

NOTICE = (
    "식품의 기준 및 규격 일부개정고시\n"
    "가상 원료 A의 잔류허용기준을 0.05 mg/kg으로 정한다. A사 확인."
)


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_ENABLED", "false")
    from app.core.config import get_settings

    get_settings.cache_clear()
    return tmp_path


def test_excerpt_when_ai_off(data_dir: Path) -> None:
    s = ai_summary.summarize_text(NOTICE, {})
    assert s.by == "excerpt"
    assert s.text.startswith("식품의 기준 및 규격")


def test_ai_summary_masks_names_and_flags_numbers(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []

    def fake(system: str, user: str, prompt_version: str, max_tokens: int = 0) -> dict[str, Any]:
        sent.append(user)
        return {"summary": "- 잔류허용기준 0.05 mg/kg 신설\n- 2027-01-01 시행 [C001]"}

    monkeypatch.setattr(llm, "call_json", fake)
    s = ai_summary.summarize_text(NOTICE, {"C001": "A사"})
    assert "A사" not in sent[0] and "[C001]" in sent[0]  # 보내기 전 가림
    assert s.by == "ai" and "A사" in s.text  # 화면에는 되돌림
    assert "0.05" not in s.unverified_numbers
    assert "2027-01-01" in s.unverified_numbers  # 원문에 없는 날짜


def test_retry_once_then_excerpt(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    def bad(*_: Any, **__: Any) -> dict[str, Any]:
        calls.append(1)
        return {"wrong": 1}

    monkeypatch.setattr(llm, "call_json", bad)
    s = ai_summary.summarize_text(NOTICE, {})
    assert len(calls) == 2 and s.by == "excerpt"


def test_summaries_endpoint_only_notices(
    client: TestClient, auth_headers: dict[str, str], data_dir: Path
) -> None:
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    client.post(
        f"/api/b1/runs/{run_id}/upload",
        json={"source": "mfds_notice", "kind": "text", "content": NOTICE},
        headers=h,
    )
    client.post(f"/api/b1/runs/{run_id}/analyze", headers=h)
    assert client.get(f"/api/b1/runs/{run_id}/summaries", headers=h).json() == {}
    made = client.post(f"/api/b1/runs/{run_id}/summaries", headers=h).json()
    assert all(v["by"] == "excerpt" for v in made.values())  # 테스트는 AI 꺼짐
    assert (data_dir / "b1_summaries.json").exists()
