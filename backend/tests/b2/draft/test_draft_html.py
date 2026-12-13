"""B2-04 [복사]·[메일 모양 보기]용 HTML API: 저장 전 글도 바꾸고, 비우면 저장된 본문."""

from fastapi.testclient import TestClient

from app.b2_mail.send import mail_html


def _first_draft(client: TestClient, h: dict[str, str]) -> dict[str, object]:
    run_id = client.post("/api/core/runs", json={"reference_date": "2026-11-25"}, headers=h).json()[
        "id"
    ]
    res = client.post(f"/api/b2/runs/{run_id}/drafts?source=sample", headers=h)
    assert res.status_code == 200, res.text
    drafts: list[dict[str, object]] = res.json()
    return drafts[0]


def test_html_uses_saved_body_and_word_links(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    d = _first_draft(client, auth_headers)
    res = client.post(f"/api/b2/drafts/{d['id']}/html", json={}, headers=auth_headers)
    assert res.status_code == 200, res.text
    out = res.json()
    # 고친 본문이 없으면 AI 본문 (글 복사본은 꾸밈 기호 __ 등을 뺀다)
    assert out["text"] == mail_html.to_plain(d["ai_body"])
    assert "<table" in out["html"]
    # 링크는 제조사명·제목 글자에 걸리고 주소가 그대로 보이지 않는다 (12/8 미팅)
    assert '<a href="https://example.com/sample/' in out["html"]
    assert ">https://" not in out["html"]


def test_html_takes_unsaved_text(client: TestClient, auth_headers: dict[str, str]) -> None:
    d = _first_draft(client, auth_headers)
    res = client.post(
        f"/api/b2/drafts/{d['id']}/html",
        json={"body": "고친 글 <b>\n출처: https://example.com/x"},
        headers=auth_headers,
    )
    out = res.json()
    assert out["text"].startswith("고친 글")
    assert "고친 글 &lt;b&gt;<br>" in out["html"]
    assert '<a href="https://example.com/x">출처</a>' in out["html"]


def test_html_unknown_draft_is_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    res = client.post("/api/b2/drafts/99999/html", json={}, headers=auth_headers)
    assert res.status_code == 404
