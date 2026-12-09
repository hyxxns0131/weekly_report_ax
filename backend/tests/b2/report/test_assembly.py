"""B2-01 조립: 섹션 이름·기간·순서·빈 섹션 빼기, 확인 목록은 check 칸에만 (샘플)."""

from fastapi.testclient import TestClient

from app.b2_mail.draft import customer, staff
from app.b2_mail.draft.service import mail_config
from app.b2_mail.report.section1_unfit import INSPECTION, category_of
from app.b2_mail.report.service import build, compose, config, section_order

# 확인 목록에만 나오는 글자들. 메일로 나가는 글에 하나라도 있으면 안 된다.
CHECK_WORDS = ("[부적합·검사지시]", "[법령 개정]", "[검역 정보 안내]", "검토 필요 · 선별")


def _report(client: TestClient, h: dict[str, str]) -> tuple[int, dict[str, str]]:
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h)
    assert rep.status_code == 200, rep.text
    return run_id, rep.json()


def test_text_is_mail_body_only_and_check_is_separate(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    _, rep = _report(client, auth_headers)
    text, check = rep["text"], rep["check"]
    assert text.startswith("1. 수입식품 부적합 내역 (부적합일자 : 11/16~11/20)\n")
    assert text.index("\n2. 통관단계 검사지시 안내\n") < text.index("\n3. 주간 법령 개정 소식\n")
    assert "주간 검역 정보 안내" not in text  # 팁이 없는 주는 섹션을 뺀다
    assert "해당 없" not in text
    assert not any(w in text for w in CHECK_WORDS)  # 메일 글에는 확인 목록이 없다
    assert "담당자 확인용" not in text and "발송 전 삭제" not in text
    assert "샘플 쌀과자" not in text  # 검토 필요 항목은 메일 글에 없다
    assert rep["section_order"] == ["unfit", "inspection", "law", "tip"]
    # 화면 상자용: 메일에 들어간 섹션만 건수와 함께 (팁 없는 주라 tip은 없음)
    counts = rep["section_counts"]
    assert set(counts) == {"unfit", "inspection", "law"}
    assert all(n >= 1 for n in counts.values())

    assert " [부적합·검사지시]" in check and "샘플 쌀과자" in check
    assert " [법령 개정]" in check and "요약을 담당자가 아직 확인하지 않은 개정" in check
    assert " [검역 정보 안내]" in check and "검역 정보 섹션을 메일에서 뺐어요" in check


def test_section_order_is_saved_and_renumbers(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """담당자가 끌어서 바꾼 순서: 저장 → 다시 조립하면 번호가 그 순서로. 부적합은 늘 맨 앞."""
    h = auth_headers
    run_id, _ = _report(client, h)
    assert client.get(f"/api/b2/runs/{run_id}/report/order", headers=h).json()["order"] == [
        "unfit",
        "inspection",
        "law",
        "tip",
    ]
    put = client.put(
        f"/api/b2/runs/{run_id}/report/order", json={"order": ["law", "unfit", "x"]}, headers=h
    )
    assert put.json()["order"] == ["unfit", "law", "inspection", "tip"]  # 모르는 이름은 버림
    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h).json()
    assert rep["section_order"] == ["unfit", "law", "inspection", "tip"]
    text = rep["text"]
    assert "\n2. 주간 법령 개정 소식\n" in text and "\n3. 통관단계 검사지시 안내\n" in text
    out, _ = build(run_id, None, "sample")  # 고객사 메일도 같은 순서
    b = customer.body(out, "C002")
    assert b.index("주간 법령 개정 소식") < b.index("통관단계 검사지시 안내")


def test_drop_section_this_week(client: TestClient, auth_headers: dict[str, str]) -> None:
    """[이번 주 빼기] (12/8 미팅): 내용이 있어도 빼고 번호를 다시 매긴다. 부적합은 뺄 수 없다."""
    h = auth_headers
    run_id, _ = _report(client, h)
    url = f"/api/b2/runs/{run_id}/report/order"
    assert client.get(url, headers=h).json()["dropped"] == []
    put = client.put(
        url,
        json={"order": ["unfit", "inspection", "law", "tip"], "dropped": ["inspection", "unfit"]},
        headers=h,
    )
    assert put.json()["dropped"] == ["inspection"]  # 부적합은 뺄 수 없다
    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h).json()
    text = rep["text"]
    assert "통관단계 검사지시 안내" not in text
    assert "\n2. 주간 법령 개정 소식\n" in text  # 3번이던 법령이 2번으로
    assert rep["section_dropped"] == ["inspection"]
    assert "inspection" in rep["section_counts"]  # 내용은 있어 화면은 '이번 주 뺌'으로 보여 준다
    out, _ = build(run_id, None, "sample")  # 고객사 메일에서도 빠진다
    assert "통관단계 검사지시 안내" not in customer.body(out, "C002")

    # 검사지시를 빼면 확인 상자의 검사지시 줄도 숨긴다
    insp = [i.raw.title for i in out.report.section1_items if category_of(i) in INSPECTION]
    assert insp and not any(t in rep["check"] for t in insp)
    # 부적합 없는 고객사 '해당 없음' 문장에서도 '검사지시'를 뺀다
    cfg = config()
    out2 = out.model_copy(update={"report": out.report.model_copy(update={"section1_items": []})})
    b = customer.body(out2, "C002")
    assert cfg["empty_section1_customer_unfit"] in b and "검사지시는 해당 없습니다" not in b

    # 예전 화면처럼 순서만 보내면 뺀 섹션은 그대로
    client.put(url, json={"order": ["unfit", "law", "inspection", "tip"]}, headers=h)
    assert client.get(url, headers=h).json()["dropped"] == ["inspection"]

    # 법령·검역 정보를 빼면 그 확인 목록도 숨긴다
    client.put(url, json={"order": ["unfit"], "dropped": ["law", "tip"]}, headers=h)
    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h).json()
    assert "주간 법령 개정 소식" not in rep["text"]
    assert " [법령 개정]" not in rep["check"] and " [검역 정보 안내]" not in rep["check"]

    # 다시 넣기
    client.put(url, json={"order": ["unfit"], "dropped": []}, headers=h)
    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h).json()
    assert "\n2. 통관단계 검사지시 안내\n" in rep["text"] and rep["section_dropped"] == []


def test_compose_drops_empty_and_numbers() -> None:
    order = section_order(["tip", "law"])
    assert order == ["unfit", "tip", "law", "inspection"]
    text = compose({"unfit": "  가", "inspection": "", "law": "  나", "tip": ""}, order)
    assert text == "1. 수입식품 부적합 내역\n  가\n\n2. 주간 법령 개정 소식\n  나"


def test_mail_drafts_have_no_check_list(client: TestClient, auth_headers: dict[str, str]) -> None:
    run_id, _ = _report(client, auth_headers)
    out, _ = build(run_id, None, "sample")
    staff_body = staff.body(out, mail_config())
    for body in (staff_body, customer.body(out, "C001"), customer.body(out, "C002")):
        assert not any(w in body for w in CHECK_WORDS)
        assert "샘플 쌀과자" not in body  # 검토 필요 항목은 어떤 메일에도 없다
    a = customer.body(out, "C001")  # A사: 부적합만 → 검사지시 섹션 없음, 법령은 2번
    assert "B사" not in a and "2. 주간 법령 개정 소식" in a and "(부적합일자 :" in a
    assert "통관단계 검사지시" not in a


def test_counts_before_build_match_build(client: TestClient, auth_headers: dict[str, str]) -> None:
    """[보고서 조립] 전에도 섹션별 건수(빠지는 섹션)를 본다. 보고서는 저장하지 않는다 (12/4 KHW)."""
    h = auth_headers
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    before = client.get(f"/api/b2/runs/{run_id}/report/counts?source=sample", headers=h)
    assert before.status_code == 200
    counts = before.json()["counts"]
    assert set(counts) == {"unfit", "inspection", "law"}  # 팁이 없는 주라 tip은 빠짐
    rep = client.post(f"/api/b2/runs/{run_id}/report?source=sample", headers=h).json()
    assert rep["section_counts"] == counts
