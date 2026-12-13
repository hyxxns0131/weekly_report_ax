"""B2-02 담당자용 메일: 실제 예시(11월 4주차) 머리말·맺음말, 확인 건수는 경고에만.

샘플 자료(가상 A사·B사)로 확인한다.
"""

from typing import Any

from fastapi.testclient import TestClient

from app.b2_mail.draft import staff
from app.b2_mail.draft.service import mail_config
from app.b2_mail.report.service import build


def _staff_draft(client: TestClient, h: dict[str, str]) -> tuple[int, dict[str, Any]]:
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    res = client.post(f"/api/b2/runs/{run_id}/drafts?source=sample", headers=h)
    assert res.status_code == 200, res.text
    drafts = [d for d in res.json() if d["kind"] == "staff_summary"]
    assert len(drafts) == 1
    return run_id, drafts[0]


def test_staff_body_follows_real_mail_layout(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    _, d = _staff_draft(client, auth_headers)
    body: str = d["ai_body"]
    # 주차 숫자는 core/period.py 결정에 따른다 (docs/b2/discussion_week_label.md)
    # 수신자·인사·보내는 사람·감사합니다는 Gmail 명함이 붙인다 → 본문은 도입 문장부터
    assert body.startswith("2026년 11월 ")
    for gone in ("수신자 제위", "안녕하세요", "담당자입니다", "감사합니다"):
        assert gone not in body
    assert "주차 수입식품 검역 관련하여, 주요한 정보를 안내드립니다.\n\n1. 수입식품" in body
    assert body.index("1. 수입식품 부적합 내역") < body.index("2. 통관단계 검사지시 안내")
    assert body.index("2. 통관단계 검사지시 안내") < body.index("3. 주간 법령 개정 소식")
    assert "주간 검역 정보 안내" not in body  # 샘플은 팁이 없는 주 → 섹션을 뺀다


def test_check_counts_go_to_warnings_not_body(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    _, d = _staff_draft(client, auth_headers)
    assert "담당자 확인용" not in d["ai_body"]
    assert "검토 필요" not in d["ai_body"]
    assert "법령 대조 불일치" not in d["ai_body"]
    assert (
        "검토 필요 1건 (① 보고서 조립의 '⚠ 메일에 넣기 전 확인할 것' 상자 참고, 메일에는 빠져 있음)"
        in d["warnings"]
    )


def test_warnings_skip_zero_counts(client: TestClient, auth_headers: dict[str, str]) -> None:
    run_id, _ = _staff_draft(client, auth_headers)
    out, _ = build(run_id, None, "sample")
    cfg = mail_config()
    assert not any("법령 대조" in w for w in staff.warnings(out, 0, cfg))
    assert "법령 대조 불일치 2건 (법령 개정 화면에서 확인)" in staff.warnings(out, 2, cfg)
    out.review_needed = 0
    assert staff.warnings(out, 0, cfg) == []


def test_subject_is_real_mail_title() -> None:
    """실제로 보낸 담당자용 메일 제목 그대로: 연도·기간 없이 (12/5 KHW 확인)."""
    from datetime import date
    from types import SimpleNamespace

    out = SimpleNamespace(
        report=SimpleNamespace(
            week_label="2026년 11월 4주차",
            period_start=date(2026, 11, 16),
            period_end=date(2026, 11, 22),
        )
    )
    title = staff.subject(out, mail_config()["subject_staff"])  # type: ignore[arg-type]
    assert title == "[통관검역1팀] 11월 4주차 수입식품 검역 소식 안내"


def test_staff_draft_subject_has_no_year_or_period(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    _, d = _staff_draft(client, auth_headers)
    assert d["subject"].startswith("[통관검역1팀] 11월 ")
    assert d["subject"].endswith("주차 수입식품 검역 소식 안내")
    assert "2026년" not in d["subject"] and "~" not in d["subject"]
