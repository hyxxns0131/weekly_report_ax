"""지난 안내 불러오기 (12/8 미팅 "지난 안내는 기간 제한 없이 다시 쓰기", 12/9 KHW)."""

from datetime import datetime

from fastapi.testclient import TestClient

from app.core.schema import MailDraft, MailKind, MailStatus
from app.core.storage import repo
from app.core.storage.local_db import create_run

LAW = (
    "# [「식품등의 표시기준」 일부개정 (제1호 · 공포·고시 2026.11.01. · 시행 2026.12.20.)]"
    "(https://a.test)\n1. 대상 제품: 과자"
)


def _week(ref: str, **body: object) -> int:
    run = create_run(ref, "test")
    repo.save_report(run.id, dict(body))
    return run.id


def test_past_reannounce_and_tips(client: TestClient, auth_headers: dict[str, str]) -> None:
    w1 = _week("2026-11-18", reannounce=LAW, tip="같은 배 함께 신고 안내", tip_topic="same_vessel")
    w2 = _week("2026-11-25", reannounce=LAW, tip="직접 쓴 안내\n둘째 줄")
    w3 = _week("2026-12-02", tip="")  # 빈 글은 목록에 안 나옴
    now = _week("2026-12-09", reannounce="이번 주 글", tip="이번 주 팁")
    # 11월 마지막 주(w2) 담당자용 메일을 보냄으로 표시
    d = repo.upsert_draft(
        MailDraft(id=0, run_id=w2, kind=MailKind.staff_summary, subject="s", ai_body="b")
    )
    repo.update_draft(d.id, status=MailStatus.sent.value, sent_at=datetime(2026, 11, 27, 9, 0))

    res = client.get(f"/api/b2/runs/{now}/report/reannounce/past", headers=auth_headers)
    assert res.status_code == 200
    rows = res.json()
    # 같은 글은 최신 주 한 줄로 합치고, 이번 주 글은 빠진다
    assert [r["run_id"] for r in rows] == [w2]
    assert rows[0]["weeks"] == 2 and rows[0]["kind"] == "law"
    assert rows[0]["title"] == "「식품등의 표시기준」" and rows[0]["sent_on"] == "11/27"
    assert rows[0]["text"] == LAW

    # 팁은 과거 메일 글도 함께 나온다(12/10) → 프로그램에서 저장한 글만 본다
    got = client.get(f"/api/b2/runs/{now}/tip/past", headers=auth_headers).json()["items"]
    tips = sorted((t for t in got if t["run_id"] is not None), key=lambda t: -t["run_id"])
    assert [(t["run_id"], t["kind"]) for t in tips] == [(w2, "own"), (w1, "fixed")]
    assert tips[0]["title"] == "직접 쓴 안내" and tips[0]["topic_id"] is None
    assert tips[1]["topic_id"] == "same_vessel" and tips[1]["sent_on"] is None
    assert w3 not in [t["run_id"] for t in tips]

    # 지난 주를 보고 있으면 이번 주 글도 '지난 안내'로 나온다 (기간 제한 없음)
    old = client.get(f"/api/b2/runs/{w1}/tip/past", headers=auth_headers).json()["items"]
    assert sorted(t["run_id"] for t in old if t["run_id"] is not None) == [w2, now]
