"""12-12 KHS 요청: 화주 목록이 바뀌면 다시 판단 · 드라이브 연결 상태 · [드라이브에서 다시 받기].
고객사는 가상 샘플(A사 C001, B사 C002 …)과 가상 화주 C009."""

import pytest
from fastapi.testclient import TestClient

from app.b1_select import pipeline
from app.b1_select.match import customer_sync, drive_status, manual_customers
from app.b1_select.match import customers as customers_mod
from app.b1_select.match.customers import Customer, Keyword
from app.core.storage import repo
from tests.b1.match.test_safety_1209 import _item, _run

NEW = Customer(
    customer_id="C009",
    display_name="가상 화주 I사",
    keywords=[Keyword(origin_country="일본", food_type="즉석조리식품")],
)


def _with_new(monkeypatch: pytest.MonkeyPatch) -> None:
    real = customers_mod.load_customers
    full = [*real(), NEW]
    for mod in (customers_mod, customer_sync, pipeline):
        monkeypatch.setattr(mod, "load_customers", lambda: full)


def _count_rejudge(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    real = pipeline.rejudge

    def spy(run_id: int) -> pipeline.RejudgeResult:
        calls.append(run_id)
        return real(run_id)

    monkeypatch.setattr(pipeline, "rejudge", spy)
    return calls


def test_changed_list_rejudges_open_week(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """화주가 늘면 화면을 안 열어도(고객사 목록·결과 읽기 때) 열린 주를 다시 판단한다."""
    run_id = _run(client, auth_headers)
    client.get("/api/b1/settings/customers", headers=auth_headers)  # 지금 목록을 기억
    katsu = _item(client, auth_headers, run_id, "카츠")
    assert all(m.customer_id != "C009" for m in repo.list_matches_for_item(katsu))

    _with_new(monkeypatch)
    calls = _count_rejudge(monkeypatch)
    client.get(f"/api/b1/runs/{run_id}/result", headers=auth_headers)  # b2·자동 탭이 읽는 곳
    assert calls == [run_id]
    assert any(m.customer_id == "C009" for m in repo.list_matches_for_item(katsu))

    client.get("/api/b1/settings/customers", headers=auth_headers)
    assert calls == [run_id]  # 그대로면 다시 안 함


def test_closed_week_and_unreadable_list_are_left(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """마감한 주는 다시 판단하지 않고, 고객사 목록을 못 읽으면 아무것도 안 한다."""
    run_id = _run(client, auth_headers)
    client.get("/api/b1/settings/customers", headers=auth_headers)
    _with_new(monkeypatch)
    calls = _count_rejudge(monkeypatch)
    monkeypatch.setattr(customer_sync, "load_error", lambda: "드라이브를 읽지 못해")
    assert customer_sync.check() == 0 and calls == []

    monkeypatch.setattr(customer_sync, "load_error", lambda: "")
    monkeypatch.setattr(customer_sync, "open_runs", lambda: [])  # 모두 마감한 경우
    assert customer_sync.check() == 0 and calls == []
    assert run_id


def test_fingerprint_ignores_names_only() -> None:
    """이름만 바뀌면 다시 판단하지 않고, 키워드가 바뀌면 다시 판단한다."""
    a = customer_sync.fingerprint([NEW])
    assert customer_sync.fingerprint([NEW.model_copy(update={"display_name": "다른 이름"})]) == a
    other = NEW.model_copy(update={"keywords": [Keyword(origin_country="일본", food_type="과자")]})
    assert customer_sync.fingerprint([other]) != a


@pytest.mark.parametrize(
    ("message", "cause"),
    [
        ("", ""),
        ("구글 로그인 토큰(token.json)이 없습니다.", "not_logged_in"),
        (
            "드라이브 저장 대기: 드라이브 올리기 실패(403): 보고서용_고객사_등록.json",
            "no_permission",
        ),
        ("드라이브 읽기 실패: 드라이브 파일 받기 실패(404)", "not_found"),
        ("드라이브에 접속하지 못했습니다", "other"),
    ],
)
def test_cause_of(message: str, cause: str) -> None:
    assert drive_status.cause_of(message) == cause


def test_status_shows_folder_and_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    """상태: 폴더 이름·ID 끝 4자리·못 올린 화주 수·원인."""
    monkeypatch.setattr(manual_customers, "folder_id", lambda: "folder-abcd1234")
    monkeypatch.setattr(drive_status, "folder_name", lambda fid: "가상 고객사 폴더")
    monkeypatch.setattr(customers_mod, "load_error", lambda: "")
    monkeypatch.setattr(
        manual_customers,
        "_state",
        lambda: {
            "customers": [],
            "pending": True,
            "message": "드라이브 저장 대기: 드라이브 올리기 실패(403)",
            "changes": {"added": ["M008"], "updated": ["M002", "M008"], "removed": ["M003"]},
        },
    )
    st = manual_customers.status()
    assert st.folder_name == "가상 고객사 폴더" and st.folder_tail == "1234"
    assert st.pending_count == 3 and st.cause == "no_permission" and "권한" in st.cause_text


def test_status_without_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(manual_customers, "folder_id", lambda: "")
    st = manual_customers.status()
    assert st.where == "local" and st.cause == "no_folder" and st.folder_tail == ""


def test_reload_button(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """[드라이브에서 다시 받기]: 바로 다시 받고, 목록이 바뀌었으면 열린 주를 다시 판단한다."""
    run_id = _run(client, auth_headers)
    client.get("/api/b1/settings/customers", headers=auth_headers)
    forced: list[bool] = []
    monkeypatch.setattr(manual_customers, "refresh", lambda force=False: forced.append(force))
    _with_new(monkeypatch)
    res = client.post("/api/b1/settings/customers/reload", headers=auth_headers).json()
    assert True in forced and res["rejudged_runs"] == 1
    assert "pending_count" in res and run_id
