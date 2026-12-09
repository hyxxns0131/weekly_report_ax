"""B1-01~07 마감 뒤 글은 다음 주로 (12-10 SAMC 답변). 모든 글은 가상이다.

담당자는 마감일(금) 17시쯤 받은 글로 보고서를 쓴다. 다음 주 수집은 지난 마감일부터 다시 받고,
지난주에 이미 받은 글은 빼서 마감 뒤에 올라온 글만 이번 주에 넣는다.
"""

from datetime import date

from fastapi.testclient import TestClient

from app.b1_select.collect.base import CollectResult
from app.b1_select.collect.service import fetch_window, save
from app.core.schema import RawItem, Source
from app.core.storage import local_db, repo
from app.core.storage.local_db import now_kst

LAST_FRIDAY = date(2026, 11, 27)  # 지난주(11/21~27) 마감일


def _run(client: TestClient, h: dict[str, str], day: str) -> int:
    res = client.post("/api/core/runs", json={"reference_date": day}, headers=h)
    return int(res.json()["id"])


def _item(n: int, run_id: int, posted: date) -> RawItem:
    return RawItem(
        id=f"impfood_unfit:{n}",
        run_id=run_id,
        source=Source.impfood_unfit,
        title=f"가상 부적합 {n}",
        body="",
        posted_at=posted,
        collected_at=now_kst(),
    )


def test_window_starts_on_last_deadline() -> None:
    assert fetch_window(date(2026, 11, 28), date(2026, 12, 4)) == (LAST_FRIDAY, date(2026, 12, 4))


def test_only_late_posts_join_next_week(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    last = _run(client, h, "2026-11-27")  # 11/21~27
    this = _run(client, h, "2026-12-04")  # 11/28~12/4
    run = local_db.get_run(this)
    assert run is not None and run.period_start == "2026-11-28"

    # 지난주 금요일 17시 전에 받은 글
    repo.save_raw(_item(1, last, LAST_FRIDAY))

    # 이번 주 수집: 지난 금요일 글 2건(1은 이미 받음, 2는 17시 뒤) + 이번 주 글 1건 + 그 전 글
    got = CollectResult(
        source="impfood_unfit",
        status="ok",
        items=[
            _item(1, this, LAST_FRIDAY),
            _item(2, this, LAST_FRIDAY),
            _item(3, this, date(2026, 12, 1)),
            _item(4, this, date(2026, 11, 26)),  # 지난 마감일 전: 밖
        ],
    )
    out = save(this, got, (date(2026, 11, 28), date(2026, 12, 4)))

    assert [i.id for i in out.items] == ["impfood_unfit:2", "impfood_unfit:3"]
    assert "마감 뒤 글 1건" in out.message
    assert "지난주에 넣은 글 1건 제외" in out.message
    assert [i.id for i in repo.list_raw(last)] == ["impfood_unfit:1"]  # 지난주 보고서 그대로


def test_same_run_recollect_keeps_late_post(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """이번 주에 한 번 더 수집해도 이미 넣은 마감 뒤 글은 빠지지 않는다."""
    this = _run(client, auth_headers, "2026-12-04")
    period = (date(2026, 11, 28), date(2026, 12, 4))
    got = CollectResult(source="impfood_unfit", status="ok", items=[_item(9, this, LAST_FRIDAY)])
    save(this, got, period)
    out = save(this, got, period)
    assert [i.id for i in out.items] == ["impfood_unfit:9"]
