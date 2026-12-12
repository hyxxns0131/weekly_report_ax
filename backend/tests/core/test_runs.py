from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.core.storage import local_db


def test_create_run_and_status(client: TestClient, auth_headers: dict[str, str]) -> None:
    res = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=auth_headers)
    assert res.status_code == 200
    run = res.json()
    # 수요일은 그 주(11/21~11/27, 12/7 결정). 보내는 월요일 11/30 기준
    assert run["week_label"] == "2026년 11월 5주차"
    assert run["created_by"] == "test_admin"

    latest = client.get("/api/core/runs/latest", headers=auth_headers).json()
    assert latest["id"] == run["id"]

    status = client.get(f"/api/core/runs/{run['id']}/status", headers=auth_headers).json()
    assert [s["key"] for s in status["steps"]] == [
        "select",
        "report",
        "draft",  # 12/8: 메일 초안 + 승인·복사 = 메일 확인·승인
    ]
    assert status["current"] == {"b1": "select", "b2": "report"}
    assert status["materials_ready"] is False
    assert status["todos"] == []
    assert not any(s["done"] for s in status["steps"])


def test_status_not_found(client: TestClient, auth_headers: dict[str, str]) -> None:
    assert client.get("/api/core/runs/999/status", headers=auth_headers).status_code == 404


def _seed(run_id: int) -> None:
    """가상 데이터: 검토 필요 검사지시 1건, 무관 1건, 법령 개정 1건 (A사·B사 같은 가명만)."""
    with local_db.connect() as conn:
        for item_id, cat, label in (
            ("manual:1", "inspection_order", "review_needed"),
            ("manual:2", "other", "irrelevant"),
        ):
            conn.execute(
                "INSERT INTO raw_item (id, run_id, source, title, body, collected_at)"
                " VALUES (?, ?, 'manual', '가상 항목', '본문', '2026-11-25T09:00:00+09:00')",
                (item_id, run_id),
            )
            conn.execute(
                "INSERT INTO selection (item_id, ai_label, ai_category) VALUES (?, ?, ?)",
                (item_id, label, cat),
            )
        conn.execute(
            "INSERT INTO extracted_info (item_id, origin_country, food_type_std, violation)"
            " VALUES ('manual:1', '가상국', '가상식품', '가상 검사 항목')"
        )
        conn.execute(
            "INSERT INTO customer_match"
            " (item_id, customer_id, ai_matched, rule, confidence, reason)"
            " VALUES ('manual:1', 'C001', 1, 'origin_food_type', 'high', '가상 근거')"
        )
        conn.execute(
            "INSERT INTO law_change_work (id, run_id, law_name, change_type, ai_summary,"
            " crosscheck) VALUES ('law:1', ?, '가상 고시', '일부개정', 'AI 요지', 'match')",
            (run_id,),
        )


def test_status_counts_and_todos(client: TestClient, auth_headers: dict[str, str]) -> None:
    run = client.post("/api/core/runs", json={}, headers=auth_headers).json()
    _seed(run["id"])
    status = client.get(f"/api/core/runs/{run['id']}/status", headers=auth_headers).json()
    steps = {s["key"]: s for s in status["steps"]}
    assert "collect" not in steps and "extract" not in steps  # 자료 선별 하나로 합침
    assert steps["select"]["state"] == "current"
    assert steps["select"]["note"].startswith("검토 필요 1건")
    assert status["current"]["b1"] == "select"
    keys = [t["key"] for t in status["todos"]]
    assert "review_needed" in keys
    todo = next(t for t in status["todos"] if t["key"] == "review_needed")
    assert todo["href"] == "/collect/?label=review_needed"


def test_customers_count_only_relevant_items(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """#107 리뷰: 검토 필요 항목에만 매칭된 고객사는 '관련 고객사'에 넣지 않는다.

    옆의 부적합·검사지시 숫자처럼 선별 '관련' 항목만 센다.
    """
    run_id = client.post("/api/core/runs", json={}, headers=auth_headers).json()["id"]
    _seed(run_id)  # C001은 검토 필요 검사지시(manual:1)에만 매칭
    c = client.get(f"/api/core/runs/{run_id}/status", headers=auth_headers).json()["counts"]
    assert (c["unfit"], c["inspection"], c["customers"]) == (0, 0, 0)


def test_week_summary_counts_and_todo_mails(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """12/6 현황 화면: 이번 주 한눈에 숫자(관련만) + 메일 할 일에 어느 메일인지."""
    run_id = client.post("/api/core/runs", json={}, headers=auth_headers).json()["id"]
    _seed(run_id)  # 검토 필요 검사지시·무관은 세지 않는다
    with local_db.connect() as conn:
        for item_id, cat in (
            ("manual:u1", "unfit"),
            ("manual:u2", "unfit"),
            ("manual:i1", "inspection_order"),
        ):
            conn.execute(
                "INSERT INTO raw_item (id, run_id, source, title, body, collected_at)"
                " VALUES (?, ?, 'manual', '가상 항목', '본문', '2026-11-25T09:00:00+09:00')",
                (item_id, run_id),
            )
            conn.execute(
                "INSERT INTO selection (item_id, ai_label, ai_category) VALUES (?, 'relevant', ?)",
                (item_id, cat),
            )
        for item_id, cid, matched in (
            ("manual:u1", "C001", 1),
            ("manual:u2", "C001", 1),
            ("manual:i1", "C002", 1),
            ("manual:u2", "C003", 0),
            ("manual:1", "C005", 1),  # 검토 필요 검사지시에만 매칭 → 세지 않는다 (#107 리뷰)
        ):
            conn.execute(
                "INSERT INTO customer_match"
                " (item_id, customer_id, ai_matched, rule, confidence, reason)"
                " VALUES (?, ?, ?, 'origin_food_type', 'high', '가상 근거')",
                (item_id, cid, matched),
            )
        for kind, cid, warnings, st in (
            ("staff_summary", None, "[]", "draft"),
            ("customer", "C001", '["경고1", "경고2"]', "draft"),
            ("customer", "C002", "[]", "approved"),
        ):
            conn.execute(
                "INSERT INTO mail_draft (run_id, kind, customer_id, subject, ai_body, warnings,"
                " status, updated_at) VALUES (?, ?, ?, '제목', '본문', ?, ?, '2026-11-25')",
                (run_id, kind, cid, warnings, st),
            )
    status = client.get(f"/api/core/runs/{run_id}/status", headers=auth_headers).json()
    c = status["counts"]
    assert (c["unfit"], c["inspection"], c["customers"], c["laws"]) == (2, 1, 2, 1)
    todos = {t["key"]: t for t in status["todos"]}
    assert todos["approval_waiting"]["href"] == "/drafts/?step=draft"
    draft = next(st for st in status["steps"] if st["key"] == "draft")
    assert (draft["name"], draft["done"]) == ("메일 확인·승인", False)
    assert draft["note"] == "경고 2건 · 승인 1/3"
    warn = todos["draft_warnings"]["mails"]
    assert [(m["customer_id"], m["warnings"]) for m in warn] == [("C001", 2)]
    waiting = todos["approval_waiting"]["mails"]
    assert [(m["kind"], m["customer_id"]) for m in waiting] == [
        ("staff_summary", None),  # 담당자용이 먼저
        ("customer", "C001"),
    ]
    assert todos["review_needed"]["mails"] == []


def test_notices_read_and_dismiss(client: TestClient, auth_headers: dict[str, str]) -> None:
    run = client.post("/api/core/runs", json={}, headers=auth_headers).json()
    url = f"/api/core/runs/{run['id']}/notices"
    empty = client.get(url, headers=auth_headers).json()
    assert empty == {"items": [], "unread": 0, "total": 0}

    _seed(run["id"])
    data = client.get(url, headers=auth_headers).json()
    ids = [n["id"] for n in data["items"]]
    assert ids == ["law:1", "inspection:manual:1"]  # 무관 항목은 빠진다
    assert data["unread"] == 2
    law = data["items"][0]
    assert law["summary"] == "AI 요지" and law["summary_is_ai"] is True
    assert law["crosscheck"] == "match"
    insp = data["items"][1]
    assert insp["customers"] == ["C001"]
    assert insp["title"] == "가상국 · 가상식품"

    res = client.patch(
        "/api/core/notices/law:1",
        json={"action": "read", "run_id": run["id"]},
        headers=auth_headers,
    )
    assert res.status_code == 200
    assert res.json()["read_by"] == "test_admin"
    data = client.get(url, headers=auth_headers).json()
    assert data["unread"] == 1 and len(data["items"]) == 2  # 읽어도 지우지 않는다

    client.patch(
        "/api/core/notices/inspection:manual:1",
        json={"action": "dismiss", "run_id": run["id"]},
        headers=auth_headers,
    )
    data = client.get(url, headers=auth_headers).json()
    assert [n["id"] for n in data["items"]] == ["law:1"]
    assert data["unread"] == 0 and data["total"] == 2


def test_notices_only_this_week_laws(client: TestClient, auth_headers: dict[str, str]) -> None:
    """12/12 KHW: 예전 규칙으로 저장돼 남은 지난 법령·식약처 공지 행은 알림에 보이지 않는다."""
    run = client.post("/api/core/runs", json={}, headers=auth_headers).json()
    start = date.fromisoformat(run["period_start"][:10])
    end = date.fromisoformat(run["period_end"][:10])
    rows = [
        ("law:old", "지난 고시", (start - timedelta(days=5)).isoformat(), None),
        ("law:edge", "마감일 고시", (start - timedelta(days=1)).isoformat(), None),
        ("law:in", "이번 주 고시", end.isoformat(), None),
        ("law:nodate", "날짜 없는 고시", None, None),
        ("notice:1", "공지 글", end.isoformat(), "식약처 공지"),
    ]
    with local_db.connect() as conn:
        for lid, name, prom, kind in rows:
            conn.execute(
                "INSERT INTO law_change_work (id, run_id, law_name, promulgated_at, kind)"
                " VALUES (?, ?, ?, ?, ?)",
                (lid, run["id"], name, prom, kind),
            )
    data = client.get(f"/api/core/runs/{run['id']}/notices", headers=auth_headers).json()
    assert sorted(n["id"] for n in data["items"]) == ["law:edge", "law:in", "law:nodate"]


def test_notices_need_login(client: TestClient) -> None:
    assert client.get("/api/core/runs/1/notices").status_code == 401
    assert client.patch("/api/core/notices/law:1", json={"action": "read"}).status_code == 401


def test_empty_fields_count_only_relevant_and_fields_of_that_kind(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """'확인 필요' 빈칸: 관련 항목만, 그 자료에 원래 있는 칸만 센다 (무관·법령 소식은 세지 않음)."""
    from datetime import datetime

    from app.core.schema import Category, ExtractedInfo, Label, RawItem, Selection, Source
    from app.core.storage import repo

    run_id = client.post(
        "/api/core/runs", json={"reference_date": "2026-11-25"}, headers=auth_headers
    ).json()["id"]

    def add(n: int, label: Label, cat: Category, **fields: str) -> None:
        iid = f"t:{run_id}:{n}"
        repo.save_raw(
            RawItem(
                id=iid,
                run_id=run_id,
                source=Source.manual,
                title="t",
                body="b",
                collected_at=datetime(2026, 11, 25, 9, 0),
            )
        )
        repo.save_selection(Selection(item_id=iid, ai_label=label, ai_category=cat))
        repo.save_extracted(ExtractedInfo(item_id=iid, **fields))

    full = {
        "product_name_ko": "가",
        "food_type_raw": "나",
        "origin_country": "다",
        "maker": "라",
        "violation": "마",
    }
    add(1, Label.relevant, Category.unfit, **{**full, "maker": ""})  # 부적합 빈칸 1
    add(2, Label.relevant, Category.inspection_order, **{**full, "violation": ""})  # 세지 않는 칸
    add(3, Label.relevant, Category.policy_news)  # 법령·정책 소식: 세지 않음
    add(4, Label.irrelevant, Category.unfit)  # 무관: 세지 않음
    assert local_db.run_counts(run_id).empty_fields == 1


def test_law_counts_split_in_period_and_reannounce(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """법령 개정은 기간 안 시행(시행일 없음 포함)과 기간 밖(재안내 후보)을 나눠 센다 (12/8)."""
    run = client.post(
        "/api/core/runs", json={"reference_date": "2026-11-25"}, headers=auth_headers
    ).json()
    with local_db.connect() as conn:
        for law_id, eff in (
            ("law:in", run["period_end"][:10]),
            ("law:none", None),
            ("law:old1", "2026-11-13"),
            ("law:old2", "2026-11-06"),
        ):
            conn.execute(
                "INSERT INTO law_change_work (id, run_id, law_name, change_type, effective_at)"
                " VALUES (?, ?, '가상 고시', '일부개정', ?)",
                (law_id, run["id"], eff),
            )
    c = client.get(f"/api/core/runs/{run['id']}/status", headers=auth_headers).json()["counts"]
    assert (c["laws"], c["laws_in"], c["laws_out"]) == (4, 2, 2)
