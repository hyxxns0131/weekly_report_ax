"""B2-07 오늘의 팁 개편 (12/10 KHW 인수인계): 분야, 주제 추가·고치기·지우기, 기준 바뀐 날짜,
'지난 팁 불러오기' 목록(주제별 묶기·같은 글 한 줄·예전 글·경고), 과거 메일 팁 글 미리 넣기.
가상 데이터만 쓴다.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.b2_mail.tips import past_list
from app.b2_mail.tips.topics import base_topics, config
from app.core.storage import repo
from app.core.storage.local_db import create_run

LINK = "국가법령정보센터 https://www.law.go.kr/법령/가상법"


def _run(client: TestClient, h: dict[str, str], ref: str = "2026-12-09") -> int:
    res = client.post("/api/core/runs", json={"reference_date": ref}, headers=h)
    run_id: int = res.json()["id"]
    return run_id


def _week(ref: str, **body: object) -> int:
    run = create_run(ref, "test")
    repo.save_report(run.id, dict(body))
    return run.id


# ------------------------------------------------------------ 분야·설정


def test_every_base_topic_has_known_category() -> None:
    cats = config()["categories"]
    assert cats == ["신고·서류", "검사", "표시·성분", "영업·기타"]
    by_cat = {t.id: t.category for t in base_topics()}
    assert by_cat["same_vessel"] == by_cat["documents"] == by_cat["japan_radiation"] == "신고·서류"
    assert by_cat["plant_quarantine"] == by_cat["inspection_lab_time"] == "검사"
    assert by_cat["labeling_claims"] == by_cat["tar_color"] == "표시·성분"
    assert by_cat["hygiene_training"] == by_cat["food_contact_scope"] == "영업·기타"
    assert "week" not in config()  # '이번 주 자료에서' 설정은 지웠다


# ------------------------------------------------------------ 주제 추가·고치기·지우기


def test_add_edit_delete_custom_topic(client: TestClient, auth_headers: dict[str, str]) -> None:
    h = auth_headers
    body = {"title": "가상 새 주제", "category": "새 분야", "guide": "가상 설명", "links": [LINK]}
    res = client.post("/api/b2/tips/topics", json=body, headers=h)
    assert res.status_code == 200, res.text
    tid = res.json()["id"]
    assert tid.startswith("custom_") and res.json()["custom"] is True
    assert res.json()["basis"] == [f"출처: {LINK}"]  # "출처:"를 앞에 붙인다

    run_id = _run(client, h)
    topics = client.get(f"/api/b2/runs/{run_id}/tips/topics", headers=h).json()
    assert topics["topics"][-1]["id"] == tid
    assert topics["categories"][-1] == "새 분야"  # 새 분야는 기본 4개 뒤에

    # 추가 주제로도 초안을 만들 수 있다 (근거 줄은 담당자가 적은 값 그대로)
    d = client.post(f"/api/b2/runs/{run_id}/tips/draft", json={"topic_id": tid}, headers=h)
    assert d.status_code == 200 and f"출처: {LINK}" in d.json()["text"]

    edit = {**body, "title": "가상 새 주제(고침)", "basis_changed_on": "2026-12-01"}
    res = client.patch(f"/api/b2/tips/topics/{tid}", json=edit, headers=h)
    assert res.status_code == 200
    assert res.json()["title"] == "가상 새 주제(고침)"
    assert res.json()["basis_changed_on"] == "2026-12-01"

    assert client.delete(f"/api/b2/tips/topics/{tid}", headers=h).status_code == 204
    ids = [
        t["id"]
        for t in client.get(f"/api/b2/runs/{run_id}/tips/topics", headers=h).json()["topics"]
    ]
    assert tid not in ids
    assert client.delete(f"/api/b2/tips/topics/{tid}", headers=h).status_code == 404


@pytest.mark.parametrize(
    ("body", "word"),
    [
        ({"title": "", "category": "검사", "links": [LINK]}, "제목"),
        ({"title": "가상", "category": "", "links": [LINK]}, "분야"),
        ({"title": "가상", "category": "검사", "links": ["링크 없는 자료 이름"]}, "근거 링크"),
        ({"title": "가상", "category": "검사", "links": []}, "근거 링크"),
    ],
)
def test_add_topic_needs_title_category_link(
    client: TestClient, auth_headers: dict[str, str], body: dict[str, object], word: str
) -> None:
    res = client.post("/api/b2/tips/topics", json=body, headers=auth_headers)
    assert res.status_code == 422 and word in res.json()["detail"]


def test_base_topic_only_basis_date(client: TestClient, auth_headers: dict[str, str]) -> None:
    """기본 주제는 지울 수 없고, 고치기는 '기준 바뀐 날짜'만 바뀐다."""
    h = auth_headers
    assert client.delete("/api/b2/tips/topics/tar_color", headers=h).status_code == 409
    res = client.patch(
        "/api/b2/tips/topics/tar_color",
        json={"title": "바꾸면 안 됨", "basis_changed_on": "2026-10-01"},
        headers=h,
    )
    assert res.status_code == 200
    assert res.json()["title"] == "식용 타르색소" and res.json()["basis_changed_on"] == "2026-10-01"
    # 날짜를 비우면 경고도 사라진다
    res = client.patch("/api/b2/tips/topics/tar_color", json={}, headers=h)
    assert res.json()["basis_changed_on"] is None


def test_topic_store_is_local_file(client: TestClient, auth_headers: dict[str, str]) -> None:
    from app.b2_mail.tips.topics import _store_path

    body = {"title": "가상", "category": "검사", "links": [LINK]}
    client.post("/api/b2/tips/topics", json=body, headers=auth_headers)
    saved = json.loads(_store_path().read_text(encoding="utf-8"))
    assert _store_path().name == "b2_tip_topics.json"
    assert saved["added"][0]["title"] == "가상"


# ------------------------------------------------------------ 과거 메일 팁 글


def test_past_mail_seed_file_rules() -> None:
    rows = past_list._seed_rows()
    assert [r["mail_no"] for r in rows] == [1, 2, 3, 4, 5, 6, 7, 9, 10]  # 8번은 팁 없음
    ids = {t.id for t in base_topics()}
    assert all(r["topic_id"] in ids for r in rows)
    for r in rows:
        text = r["text"]
        assert text.rstrip().splitlines()[-1].startswith("출처:")
        for line in text.splitlines():
            if line.startswith("|"):
                assert "화주" not in line  # 표의 화주 칸은 뺐다
        assert "감사합니다" not in text and "매주 검역 관련하여" not in text  # 공통 문장은 뺐다
    # 그림이 있던 메일(3·7번)은 글 끝에 적어 둔다
    by_no = {r["mail_no"]: r["text"] for r in rows}
    assert "그림 2장" in by_no[3] and "사진 3장" in by_no[7]


def test_seed_never_has_customer_name(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """가짜 회사명 'A사'가 든 시험 파일을 넣으면 걸러지는지(검사 방법이 동작하는지) 확인."""
    fake = tmp_path / "past_tips.json"
    fake.write_text(
        json.dumps(
            {
                "items": [
                    {
                        "mail_no": 1,
                        "week_label": "2026년 8월 1주차",
                        "sent_on": "2026-08-03",
                        "topic_id": "tar_color",
                        "text": "A사 안내\n출처: (확인 필요)",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(past_list, "PAST_TIPS_JSON", fake)
    names = ("A사",)
    assert any(n in r["text"] for r in past_list._seed_rows() for n in names)
    monkeypatch.undo()
    real = json.dumps(past_list._seed_rows(), ensure_ascii=False)
    assert not any(n in real for n in ("A사", "B사", "C001", "C002"))


# ------------------------------------------------------------ 지난 팁 목록


def test_past_tips_grouped_newest_first(client: TestClient, auth_headers: dict[str, str]) -> None:
    w1 = _week("2026-11-25", tip="가상 직접 쓴 글\n출처: https://a.test")
    w2 = _week("2026-12-02", tip="가상 타르색소 새 글", tip_topic="tar_color")
    w3 = _week("2026-11-18", tip="예전 이번 주 주제 글", tip_topic="week_unfit_1")
    now = _week("2026-12-09")
    res = client.get(f"/api/b2/runs/{now}/tip/past", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["warn"] == "⚠ 기준이 바뀌기 전 글 — 확인 필요"
    rows = data["items"]

    groups = [r["group"] for r in rows]
    # 분야 순서 → 예전 주제 → 직접 쓴 글
    order = ["신고·서류", "검사", "표시·성분", "영업·기타", "예전 주제", "직접 쓴 글"]
    assert [g for g in order if g in groups] == list(dict.fromkeys(groups))
    assert groups[-1] == "직접 쓴 글" and rows[-1]["run_id"] == w1

    tar = [r for r in rows if r["topic_id"] == "tar_color"]
    assert [r["run_id"] for r in tar] == [w2, None]  # 프로그램 새 글이 위, 과거 메일 4번이 아래
    assert tar[0]["older"] is False and tar[1]["older"] is True
    assert (
        tar[1]["from_mail"] and tar[1]["mail_week"] == "9월 2주차" and tar[1]["sent_on"] == "9/14"
    )

    plant = [r for r in rows if r["topic_id"] == "plant_quarantine"]
    assert [r["key"] for r in plant] == ["mail:3", "mail:1"]  # 같은 주제 2통: 최근 메일이 위

    old = next(r for r in rows if r["run_id"] == w3)
    assert old["kind"] == "other" and old["group"] == "예전 주제"  # 지운 주제 글도 남는다
    assert all(r["basis_changed"] is False for r in rows)


def test_past_tip_same_text_as_mail_is_one_line(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    mail4 = next(r for r in past_list._seed_rows() if r["mail_no"] == 4)["text"].strip()
    w = _week("2026-12-02", tip=mail4, tip_topic="tar_color")
    now = _week("2026-12-09")
    rows = client.get(f"/api/b2/runs/{now}/tip/past", headers=auth_headers).json()["items"]
    same = [r for r in rows if r["text"] == mail4]
    assert len(same) == 1 and same[0]["run_id"] == w and same[0]["weeks"] == 2


def test_past_tip_warns_before_basis_change(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    h = auth_headers
    w = _week("2026-12-02", tip="가상 타르색소 새 글", tip_topic="tar_color")  # 마감 12/4
    now = _week("2026-12-09")
    client.patch(
        "/api/b2/tips/topics/tar_color", json={"basis_changed_on": "2026-12-01"}, headers=h
    )
    rows = client.get(f"/api/b2/runs/{now}/tip/past", headers=h).json()["items"]
    tar = {r["key"]: r for r in rows if r["topic_id"] == "tar_color"}
    assert tar[f"run:{w}"]["basis_changed"] is False  # 12/4에 쓴 글은 바뀐 뒤
    assert tar["mail:4"]["basis_changed"] is True  # 9/14 메일 글은 바뀌기 전 → 경고, 숨기지 않음
