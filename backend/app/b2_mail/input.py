"""b1 결과 읽기 (KHW). b1 코드를 import하지 않고 API 응답만 쓴다 (AGENTS.md 5-6).

- 기본: 같은 PC의 FastAPI에 GET /api/b1/runs/{run_id}/result (로그인 토큰을 그대로 넘긴다).
- source="sample"이면 samples/b1_output/sample_week.json (b1 준비 전 개발·테스트용).
"""

import json
import os
from pathlib import Path
from typing import Any

import httpx

from app.core.config import REPO_ROOT, get_settings
from app.core.schema import WeeklySelection

SAMPLE = REPO_ROOT / "samples" / "b1_output" / "sample_week.json"


class B1Unavailable(Exception):
    """b1 결과를 못 읽음. status_code는 화면으로 넘길 HTTP 코드.

    409 = 자료 선별에 '검토 필요'가 남아 있음 (b1 #86). 이때 메시지는 b1이 준 문구 그대로다.
    """

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def _detail(res: httpx.Response) -> str | None:
    try:
        detail = res.json().get("detail")
    except (ValueError, AttributeError):
        return None
    return detail if isinstance(detail, str) and detail.strip() else None


def _base() -> str:
    # 배포(Vercel)에서는 서버가 자기 주소(127.0.0.1)로 닿지 않는다 → 공개 주소를 쓴다 (12-13 KHS)
    if base := os.environ.get("B1_API_BASE", "").rstrip("/"):
        return base
    s = get_settings()
    return f"http://{s.api_host}:{s.api_port}/api/b1"


def _get(path: str, token: str | None) -> Any:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        res = httpx.get(f"{_base()}{path}", headers=headers, timeout=30)
    except httpx.HTTPError as e:
        raise B1Unavailable(f"b1 결과를 읽지 못했습니다: {e}") from e
    if res.status_code == 409:
        # 검토 필요가 남음: b1 문구를 그대로 보여 준다 (숫자만 보이면 무엇을 할지 모른다)
        msg = (
            _detail(res)
            or "자료 선별에 '검토 필요'가 남아 있습니다. 관련/무관으로 모두 정해 주세요."
        )
        raise B1Unavailable(msg, status_code=409)
    if res.status_code != 200:
        raise B1Unavailable(f"b1 결과를 읽지 못했습니다 ({res.status_code})")
    return res.json()


def load_selection(run_id: int, token: str | None, source: str = "api") -> WeeklySelection:
    if source == "sample":
        return WeeklySelection.model_validate(json.loads(Path(SAMPLE).read_text(encoding="utf-8")))
    return WeeklySelection.model_validate(_get(f"/runs/{run_id}/result", token))


def load_customer_names(token: str | None, source: str = "api") -> dict[str, str]:
    """가명 ID → 화면 표시명. 실명은 이 PC 화면·메일 초안 안에서만 쓴다."""
    if source == "sample":
        # 가상 고객사만 (config/b1/customers/sample_*.json과 같게). C003은 LSH demo_week.json용.
        return {"C001": "A사", "C002": "B사", "C003": "C사"}
    rows: list[dict[str, Any]] = _get("/settings/customers", token)
    return {r["customer_id"]: r["display_name"] for r in rows}


def load_reannounce(run_id: int, token: str | None, source: str = "api") -> list[dict[str, Any]]:
    """이 주 재안내 글에 든 법령 + [재안내 허용] 법령 (b1 #96, #165부터 law/announced.mail_items).

    고객사 메일 거르기·허용 취소 경고(_allowed_heads·_law_who)가 쓴다. 고르기 목록은
    load_reannounce_candidates를 쓴다. 칸 값 그대로 돌려준다.
    """
    if source == "sample":
        return []
    rows: list[dict[str, Any]] = _get(f"/runs/{run_id}/law/reannounce", token)
    return rows


def load_reannounce_candidates(
    run_id: int, token: str | None, source: str = "api"
) -> list[dict[str, Any]]:
    """재안내 고르기 목록 = b1 재안내 후보 (#165, 12/11 LSH).

    예전에 안내한 법령(마감한 주에 나간 법령 + 과거 메일) 중 시행일이 마감일 기준 앞뒤 6개월 안.
    한 줄 = {item(ReannounceItem 칸), when, last_announced, how}. 정렬은 b1이 해서 준다.
    """
    if source == "sample":
        return []
    rows: list[dict[str, Any]] = _get(f"/runs/{run_id}/law/reannounce/candidates", token)
    return rows


def load_law_customers(
    run_id: int, token: str | None, source: str = "api"
) -> dict[str, list[str]] | None:
    """법령별 관련 고객사 {법령 id: [고객사 가명 ID]} (b1 #115, 12/7).

    LSH 법령 카드에서 고른 고객사. 메일로 가는 법령만 들어 있고, 고객사가 없는 법령은 빈 목록.
    샘플에는 이 정보가 없어 None(= 거르지 않고 모든 고객사에 넣음)을 돌려준다.
    """
    if source == "sample":
        return None
    rows: dict[str, list[str]] = _get(f"/runs/{run_id}/law/customers", token)
    return rows
