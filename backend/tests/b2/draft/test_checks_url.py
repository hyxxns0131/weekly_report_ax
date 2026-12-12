"""B2-02 경고: 링크 안 숫자는 '원문에 없는 숫자'로 잡지 않는다. 가상 샘플 자료로 확인한다."""

from fastapi.testclient import TestClient

from app.b2_mail.draft import checks
from app.b2_mail.report.service import build


def _run(client: TestClient, h: dict[str, str]) -> int:
    res = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h)
    run_id: int = res.json()["id"]
    return run_id


def test_staff_draft_has_no_number_warning_from_links(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    run_id = _run(client, auth_headers)
    res = client.post(f"/api/b2/runs/{run_id}/drafts?source=sample", headers=auth_headers)
    assert res.status_code == 200, res.text
    staff = next(d for d in res.json() if d["kind"] == "staff_summary")
    assert not any("원문에 없는 숫자" in w for w in staff["warnings"])


def test_made_up_number_outside_link_is_still_caught(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    run_id = _run(client, auth_headers)
    _, ws = build(run_id, None, "sample")
    found = checks.check("검출량 0.35 mg/kg https://example.com/A01B02", ws, [])
    assert "원문에 없는 숫자: 0.35" in found
    assert not any("01" in w or "02" in w for w in found)


def test_missing_link_counts_as_missing_source(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """12/8 미팅: 제조사명·검사지시 제목에 걸 주소가 없으면 "(출처 확인 필요)".

    출처 누락으로 센다.
    """
    run_id = _run(client, auth_headers)
    _, ws = build(run_id, None, "sample")
    body = "| 가상 회사 (출처 확인 필요) |\n   # 제목 (출처 확인 필요)\n   출처: 확인 필요"
    assert "출처 누락 3건" in checks.check(body, ws, [])
    linked = "| [가상 회사](https://example.com/sample/unfit/1) |"
    assert not any(w.startswith("출처 누락") for w in checks.check(linked, ws, []))


def test_saved_reannounce_numbers_are_known(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """12/12 KHW: 재안내 글의 지난 법령 번호·시행일(예: 79호, 2027년)은 이번 주 원문에 없지만
    담당자가 저장한 글이라 원문으로 본다. 저장 안 한 숫자는 그대로 잡는다."""
    run_id = _run(client, auth_headers)
    _, ws = build(run_id, None, "sample")
    body = "「가상 표시기준」 (제2026-79호 · 시행 2027.12.31.) 검출량 0.35"
    assert "79" in " ".join(checks.check(body, ws, []))
    res = client.put(
        f"/api/b2/runs/{run_id}/report/reannounce",
        json={"text": "# 「가상 표시기준」 (제2026-79호 · 시행 2027.12.31.)"},
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text
    found = checks.check(body, ws, [], checks.saved_texts(run_id))
    assert "원문에 없는 숫자: 0.35" in found
