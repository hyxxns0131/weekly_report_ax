"""B2-03 고객사 메일의 법령 섹션: LSH 법령 카드에서 고른 고객사에만 (b1 /law/customers, 12/7).

가상 고객사(C001~C003)와 b1 데모 결과(samples/b1_output/demo_week.json)만 쓴다.
"""

import json
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b2_mail.report.section2_law import for_customer
from app.core.config import REPO_ROOT
from app.core.schema import LawChange

DEMO = REPO_ROOT / "samples" / "b1_output" / "demo_week.json"


def _law(law_id: str, name: str) -> LawChange:
    return LawChange(
        id=law_id,
        law_name=name,
        kind="행정규칙",
        change_type="일부개정",
        effective_at=date(2026, 11, 20),
    )


def _head(name: str) -> str:
    return f"# 「{name}」 일부개정 (제1호 · 공포·고시 2026.11.01. · 시행 2026.11.20.)"


def test_no_info_keeps_everything() -> None:
    laws = [_law("law:1", "가상 고시 가")]
    assert for_customer(laws, "재안내 글", "C001", None) == (laws, "재안내 글")


def test_new_laws_go_only_to_chosen_customers() -> None:
    laws = [_law("law:1", "가상 고시 가"), _law("law:2", "가상 고시 나"), _law("law:3", "가상 다")]
    picked = {"law:1": ["C001"], "law:2": []}  # law:3은 b1 목록에 없음 → 빠뜨리지 않게 넣는다
    kept, _ = for_customer(laws, None, "C001", picked)
    assert [c.id for c in kept] == ["law:1", "law:3"]
    kept, _ = for_customer(laws, None, "C002", picked)
    assert [c.id for c in kept] == ["law:3"]


def test_reannounce_blocks_filtered_by_law_name() -> None:
    text = "\n".join(
        [
            "담당자가 직접 쓴 앞글",
            _head("가상 고시 가"),
            "1. 대상 제품: 가",
            _head("가상 고시 나"),
            "1. 대상 제품: 나",
        ]
    )
    ids = {"가상 고시 가": "law:1", "가상 고시 나": "law:2"}
    picked = {"law:1": ["C001"], "law:2": ["C002"]}
    _, again = for_customer([], text, "C001", picked, ids)
    assert again is not None
    assert "직접 쓴 앞글" in again and "대상 제품: 가" in again and "대상 제품: 나" not in again
    _, again = for_customer([], text, "C003", picked, ids)
    assert again == "담당자가 직접 쓴 앞글"  # 직접 쓴 글은 그대로


def test_reannounce_with_only_unpicked_laws_is_dropped() -> None:
    text = "\n".join([_head("가상 고시 가"), "1. 대상 제품: 가"])
    _, again = for_customer([], text, "C002", {"law:1": ["C001"]}, {"가상 고시 가": "law:1"})
    assert again is None
    # 법령명을 모르면(id 없음) 빠뜨리지 않게 그대로 둔다
    _, again = for_customer([], text, "C002", {"law:1": ["C001"]}, {})
    assert again == text


def test_customer_mail_uses_law_customers(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """데모 법령(law:DEMO0001)을 A사(C001)에만 고르면 다른 고객사 메일에는 법령 섹션이 없다."""
    from app.b2_mail import input as b2_input
    from app.b2_mail.draft import service

    data: dict[str, Any] = json.loads(DEMO.read_text(encoding="utf-8"))
    law_name = data["law_changes"][0]["law_name"]
    monkeypatch.setattr(b2_input, "SAMPLE", DEMO)
    monkeypatch.setattr(service, "load_law_customers", lambda *_a, **_k: {"law:DEMO0001": ["C001"]})
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-20"}, headers=h).json()[
        "id"
    ]
    res = client.post(f"/api/b2/runs/{run_id}/drafts?source=sample", headers=h)
    assert res.status_code == 200, res.text
    drafts = res.json()
    staff = next(d for d in drafts if d["kind"] == "staff_summary")
    assert law_name in staff["ai_body"]  # 담당자 메일은 그대로 모두
    customers = {d["customer_id"]: d["ai_body"] for d in drafts if d["kind"] == "customer"}
    assert "C001" in customers and len(customers) > 1
    for cid, body in customers.items():
        assert (law_name in body) == (cid == "C001"), cid
