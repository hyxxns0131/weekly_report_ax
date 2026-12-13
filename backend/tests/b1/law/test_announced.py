"""재안내 후보 = 예전에 안내한 법령 + 시행 6개월 전 ~ 시행 뒤 6개월 (12-10 KHW 인수인계).

법령은 모두 가상이다. 이번 주 = 2026-12-07 ~ 12-11(마감).
후보 시행일 범위 = 2026-06-11 ~ 2027-06-11.
"""

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.b1_select.law import announced, reannounce
from app.core.config import get_settings
from app.core.schema import LawChange
from app.core.storage import local_db, repo


@pytest.fixture
def h(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, str]:
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))  # 허용 기록·법령 기록을 임시 폴더에
    get_settings.cache_clear()
    seed = tmp_path / "seed.json"
    seed.write_text(
        json.dumps(
            {
                "laws": [
                    {
                        "law_name": "과거 메일 고시",
                        "announced_week": "2026년 11월 4주차",
                        "effective_at": "2026-12-31",
                    },
                    {
                        "law_name": "시행일 미정 시행규칙",
                        "announced_week": "2026년 10월 4주차",
                        "announced_on": "2026-10-26",
                        "effective_at": None,
                    },
                    {
                        "law_name": "오래된 시행일 미정 고시",
                        "announced_week": "2026년 5월 4주차",
                        "announced_on": "2026-05-25",
                        "effective_at": None,
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(announced, "SEED_FILE", seed)
    return auth_headers


def _run(client: TestClient, h: dict[str, str], day: str) -> int:
    return int(client.post("/api/core/runs", json={"reference_date": day}, headers=h).json()["id"])


def _law(n: str, prom: str | None, eff: str | None) -> LawChange:
    return LawChange(
        id=f"law:{n}",
        law_name=f"가상 고시 {n}",
        promulgated_at=date.fromisoformat(prom) if prom else None,
        effective_at=date.fromisoformat(eff) if eff else None,
    )


def test_window_six_months_each_way() -> None:
    assert announced.window(date(2026, 12, 11)) == (date(2026, 6, 11), date(2027, 6, 11))
    assert announced.add_months(date(2026, 8, 31), 6) == date(2027, 2, 28)


def test_candidates_need_announcement_and_window(client: TestClient, h: dict[str, str]) -> None:
    a = _run(client, h, "2026-10-21")  # 10/19~10/23 주
    b = _run(client, h, "2026-11-04")  # 11/2~11/6 주
    c = _run(client, h, "2026-11-18")  # 마감 안 한 주
    now = _run(client, h, "2026-12-09")  # 이번 주 (마감 12/11)

    # A주: 새 법령 2건 안내 (하나는 시행 3개월 뒤 → 후보, 하나는 시행 7개월 전에 끝남 → 아님)
    repo.save_law(a, _law("soon", "2026-10-20", "2027-03-01"))
    repo.save_law(a, _law("old", "2026-10-20", "2026-05-01"))
    local_db.close_run(a, "tester")
    # B주: 지난 법령을 [재안내] 허용해서 안내 + 메일 탭 재안내 글에 이름만 적은 법령
    repo.save_law(b, _law("re", "2026-03-02", "2026-08-01"))
    repo.save_law(b, _law("typed", "2026-03-02", "2026-09-01"))
    reannounce.set_allowed(b, "law:re", True)
    repo.save_report(
        b,
        {
            "reannounce": "# 「가상 고시 typed」 일부개정 (공포·고시 2026.03.02. · "
            "시행 2026.09.01.)\n1. 대상 제품: …"
        },
    )
    local_db.close_run(b, "tester")
    # C주: 마감 전 → 아직 안내한 것이 아니다
    repo.save_law(c, _law("open", "2026-11-17", "2027-01-01"))
    # 이번 주 새 법령은 선별 화면에서 안내하므로 후보가 아니다
    repo.save_law(now, _law("soon", "2026-10-20", "2027-03-01"))  # 같은 법령이 이번 주 목록에도
    repo.save_law(now, _law("new", "2026-12-08", "2027-02-01"))

    res = client.get(f"/api/b1/runs/{now}/law/reannounce/candidates", headers=h)
    assert res.status_code == 200, res.text
    rows = [(r["item"]["law_name"], r["when"], r["how"]) for r in res.json()]
    assert rows == [
        ("과거 메일 고시", "곧 시행", "과거 메일"),  # 12/31
        ("가상 고시 soon", "곧 시행", "새 법령"),  # 2027-03-01
        ("가상 고시 typed", "이미 시행", "재안내"),  # 2026-09-01 (최근 시행 먼저)
        ("가상 고시 re", "이미 시행", "재안내"),  # 2026-08-01
        # 시행일 없음: 10/26 안내 → 2027-04-26까지. 5/25 안내는 11/25에 끝나 빠진다 (12-11 KHW)
        ("시행일 미정 시행규칙", "시행일 확인 필요", "과거 메일"),
    ]
    first = res.json()[1]
    assert first["last_announced"] == local_db.get_run(a).week_label  # type: ignore[union-attr]
    assert "다시 안내드립니다" in first["item"]["text"]

    # 마감을 풀면 그 주 안내 기록도 빠진다
    local_db.reopen_run(b)
    names = [r.item.law_name for r in announced.candidates(now)]
    assert "가상 고시 re" not in names and "가상 고시 typed" not in names


def test_real_seed_on_dec_14(
    client: TestClient, h: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """인수인계 예: 12/14 발송 주 → 주류 경고문구·GMO 표시가 후보, 기능성 광고는 아직.
    학명 서류는 근거 고시를 못 찾아 시드에서 뺐다 (12-12 KHW)."""
    monkeypatch.setattr(
        announced, "SEED_FILE", announced.REPO_ROOT / "backend/config/b1/law_announced_seed.json"
    )
    now = _run(client, h, "2026-12-09")
    names = [r.item.law_name or "" for r in announced.candidates(now)]
    assert any("유전자변형" in n for n in names)
    assert any("경고문구" in n for n in names)
    assert not any("학명" in n for n in names)
    assert not any("기능성 표시" in n for n in names)  # 시행 2028-01-01
    assert not any("건강기능식품의 표시기준" in n for n in names)  # 법제처 시행 2028-01-01
    # 출처를 못 찾은 2건(입법예고 시행규칙, ePhyto)은 시드에서 뺐다 (12-11 결정)
    assert not any("시행규칙" in n or "ePhyto" in n for n in names)

    # 과거 메일 제목으로 찾기 (띄어쓰기·가운뎃점 무시)
    found = client.get(
        f"/api/b1/runs/{now}/law/reannounce/candidates", params={"q": "과음 경고문구"}, headers=h
    ).json()
    assert [r["mail_title"] for r in found] == ["과음 경고문구·경고그림 표시내용 개정 (11/9 시행)"]
    gmo = announced.candidates(now, q="GMO 표시 의무")
    assert [c.item.law_name for c in gmo] == ["유전자변형식품등의 표시기준"]


def test_reannounce_goes_to_customers_who_got_it(
    client: TestClient, h: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """재안내 법령을 받을 고객사: 예전에 받은 고객사 → 기록 없으면 지금 판단 → 없으면 빈 목록.

    빈 목록이면 메일 탭이 고객사 메일에서 빼고 담당자용 요약에만 넣는다(목록에 없으면 모두에 넣음).
    """
    from app.b1_select.law import customers as law_customers
    from app.core.schema import Confidence, CustomerMatch, MatchRule

    a = _run(client, h, "2026-11-04")  # 11/2~11/6 주: A사(C001)에게만 안내하고 마감
    now = _run(client, h, "2026-12-09")
    repo.save_law(a, _law("sent", "2026-11-03", "2027-01-15"))
    law_customers._keep(  # noqa: SLF001 - 마감 전 마지막 판단 = 메일로 간 값
        a,
        "law:sent",
        [
            CustomerMatch(
                item_id="law:sent",
                customer_id="C001",
                ai_matched=True,
                rule=MatchRule.food_type_only,
                confidence=Confidence.medium,
                reason="가상",
            )
        ],
    )
    local_db.close_run(a, "tester")

    # 이번 주: 보고서 자동 생성처럼 이 주 목록에 없는 지난 법령을 재안내 글에 이름으로만 넣는다
    repo.save_law(now, _law("none", "2026-03-02", "2026-12-20"))
    reannounce.set_allowed(now, "law:none", True)
    head = "# [「{}」 일부개정 (공포·고시 2026.03.02. · 시행 {})](https://example.org/{})"
    text = "\n".join(
        [
            head.format("가상 고시 sent", "2027.01.15.", "sent"),
            "# 요약 : 「가상 요약 속 법령」에 따라 …",  # 제목 줄이 아니면 법령으로 보지 않는다
            head.format("가상 고시 none", "2026.12.20.", "none"),
            head.format("어디에도 없는 고시", "2026.12.01.", "x"),  # 자동 생성이 다시 찾은 법령
        ]
    )
    repo.save_report(now, {"reannounce": text})
    monkeypatch.setattr(law_customers, "load_customers", lambda: [])
    monkeypatch.setattr(law_customers, "live_ids", lambda customers=None: None)

    names = {r.law_name: r.law_id for r in announced.mail_items(now)}
    assert names == {
        "가상 고시 sent": "law:sent",
        "가상 고시 none": "law:none",
        "어디에도 없는 고시": "text:어디에도없는고시",
    }
    got = law_customers.for_mail(now)
    assert got["law:sent"] == ["C001"]  # 예전에 받은 A사에게만
    assert got["law:none"] == []  # 기록도 관련 고객사도 없음 → 담당자용 요약에만
    assert got["text:어디에도없는고시"] == []  # 목록에 있어야 모든 고객사로 새지 않는다
    # 어느 목록에도 없는 법령은 제목 줄에 적힌 날짜·링크로 채운다 ('확인 필요'로 안 보이게)
    unknown = next(x for x in announced.mail_laws(now) if x.id == "text:어디에도없는고시")
    assert (unknown.change_type, unknown.promulgated_at, unknown.effective_at) == (
        "일부개정",
        date(2026, 3, 2),
        date(2026, 12, 1),
    )
    assert unknown.source_url == "https://example.org/x"

    res = client.get(f"/api/b1/runs/{now}/law/reannounce", headers=h)
    assert len(res.json()) == 3


def test_same_law_from_seed_and_db_shows_once(client: TestClient, h: dict[str, str]) -> None:
    """시드에 있는 법령을 프로그램에서 다시 보내고 마감하면 한 줄만 (최근 안내). 12-11 KHW 리뷰.

    같은 이름이라도 시행일이 다르면 다른 개정이라 둘 다 남는다.
    """
    a = _run(client, h, "2026-12-02")  # 11/30~12/4 주
    now = _run(client, h, "2026-12-09")
    dup = _law("dup", "2026-03-02", "2026-12-31").model_copy(update={"law_name": "과거 메일 고시"})
    other = _law("other", "2026-03-02", "2027-02-01").model_copy(
        update={"law_name": "과거 메일 고시"}
    )
    repo.save_law(a, dup)
    repo.save_law(a, other)
    reannounce.set_allowed(a, "law:dup", True)
    reannounce.set_allowed(a, "law:other", True)
    local_db.close_run(a, "tester")

    rows = [
        (c.item.law_id, c.how, c.last_announced)
        for c in announced.candidates(now)
        if c.item.law_name == "과거 메일 고시"
    ]
    week = local_db.get_run(a).week_label  # type: ignore[union-attr]
    assert rows == [("law:dup", "재안내", week), ("law:other", "재안내", week)]
