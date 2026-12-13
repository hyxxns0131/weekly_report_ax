"""다른 주에 이미 넣은 원문은 그 주에 둔다 (12-10 버그 수정). 모든 글은 가상이다.

원문은 id 하나에 한 줄이라, 다음 주에 같은 글을 다시 받으면 지난주 줄이 이번 주로 옮겨졌다.
예) 마감한 주의 검사지시(기간이 몇 달이라 매주 다시 받음)가 그 주에서 사라지고 이번 주에 또 뜸.
"""

from datetime import date

from fastapi.testclient import TestClient

from app.b1_select.collect.base import CollectResult
from app.b1_select.collect.service import save
from app.core.schema import RawItem, Source
from app.core.storage import local_db, repo
from app.core.storage.local_db import now_kst


def _run(client: TestClient, h: dict[str, str], day: str) -> int:
    res = client.post("/api/core/runs", json={"reference_date": day}, headers=h)
    return int(res.json()["id"])


def _inspection(run_id: int, n: int = 1) -> RawItem:
    return RawItem(
        id=f"impfood_inspection:{n}",
        run_id=run_id,
        source=Source.impfood_inspection,
        title=f"가상국 냉동새우 정밀검사 {n} (12/1~2/28)",
        body="",
        posted_at=date(2026, 12, 1),
        collected_at=now_kst(),
    )


def _ids(run_id: int) -> list[str]:
    return [i.id for i in repo.list_raw(run_id)]


def test_closed_week_keeps_its_inspection_order(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    h = auth_headers
    last = _run(client, h, "2026-12-04")  # 지난주
    this = _run(client, h, "2026-12-11")  # 이번 주
    repo.save_raw(_inspection(last))
    local_db.close_run(last, "tester")  # 메일 보내고 마감

    # 이번 주 자동 수집이 같은 검사지시를 다시 받는다 (+ 새 검사지시 1건)
    got = CollectResult(
        source="impfood_inspection",
        status="ok",
        items=[_inspection(this, 1), _inspection(this, 2)],
    )
    res = save(this, got, auto=True)
    assert _ids(last) == ["impfood_inspection:1"]  # 마감한 주에 그대로
    assert _ids(this) == ["impfood_inspection:2"]  # 이번 주에는 새 글만
    assert "이미 넣은 주에 둔 글" in res.message and "1건" in res.message

    # 수동 업로드로 다시 넣어도 마감한 주에서는 빼 오지 않는다
    save(this, CollectResult(source="manual", status="ok", items=[_inspection(this, 1)]))
    assert _ids(last) == ["impfood_inspection:1"]


def test_open_week_auto_keeps_manual_moves(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    h = auth_headers
    last = _run(client, h, "2026-12-04")  # 마감 전 지난주
    this = _run(client, h, "2026-12-11")
    repo.save_raw(_inspection(last))
    got = CollectResult(source="impfood_inspection", status="ok", items=[_inspection(this)])
    save(this, got, auto=True)
    assert _ids(last) == ["impfood_inspection:1"]  # 자동 수집은 지난주에 둔다
    # 담당자가 일부러 이번 주에 올리면 옮긴다 (예전과 같음)
    save(this, CollectResult(source="manual", status="ok", items=[_inspection(this)]))
    assert _ids(this) == ["impfood_inspection:1"] and _ids(last) == []


def test_same_week_rerun_still_collects(client: TestClient, auth_headers: dict[str, str]) -> None:
    """같은 주에 다시 만든 실행은 막지 않는다 (carry_over와 같은 주 다시 받기)."""
    h = auth_headers
    run = _run(client, h, "2026-12-09")
    repo.save_raw(_inspection(run))
    got = CollectResult(source="impfood_inspection", status="ok", items=[_inspection(run)])
    res = save(run, got, auto=True)
    assert _ids(run) == ["impfood_inspection:1"] and "이미 넣은 주" not in res.message
