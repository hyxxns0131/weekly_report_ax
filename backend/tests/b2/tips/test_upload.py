"""B2-07 'AI활용 주간 검역 정보 만들기': 올린 자료 검사·고객사 이름 지키기·요약 초안.

가상 데이터와 가짜 AI만 쓴다."""

import base64
import io
import zipfile
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.b2_mail.report import section3_tip as s3
from app.b2_mail.tips import upload
from app.b2_mail.tips.upload import SummarizeIn, UploadedFile, UploadProblem
from app.core import llm
from app.core.config import get_settings

NAMES = {"C001": "A사", "C002": "B사"}
REPLY = {
    "title": "글루텐 프리 표시 조건",
    "points": ["글루텐 프리 표시와 관련하여 안내드립니다.", "기준은 20mg/kg 이하입니다."],
    "notes": [],
    "closing": "신규 제품 수입 시 참고 부탁드립니다.",
}


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _file(name: str, raw: bytes = b"x", mime: str = "") -> UploadedFile:
    return UploadedFile(name=name, mime=mime, data=_b64(raw))


def _hwpx(*paras: str) -> bytes:
    xml = "".join(f"<hp:p><hp:run><hp:t>{p}</hp:t></hp:run></hp:p>" for p in paras)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Contents/section0.xml", f"<hs:sec>{xml}</hs:sec>")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _llm_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("LLM_ENABLED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _fake(monkeypatch: pytest.MonkeyPatch, reply: Any = REPLY) -> list[dict[str, Any]]:
    """call_json을 가짜로 (실제 AI 호출 없음). 보낸 글·파일을 기록한다."""
    calls: list[dict[str, Any]] = []

    def fake(
        system: str,
        user: str,
        prompt_version: str,
        max_tokens: int = 1500,
        files: list[llm.Attachment] | None = None,
    ) -> Any:
        calls.append({"system": system, "user": user, "files": files or [], "v": prompt_version})
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(llm, "call_json", fake)
    return calls


# ------------------------------------------------------------ 올린 것 검사


def test_hwpx_text_reads_paragraphs() -> None:
    assert upload.hwpx_text(_hwpx("첫 줄", "둘째 <줄>")) == "첫 줄\n둘째"


def test_prepare_problems() -> None:
    with pytest.raises(UploadProblem, match="요약할 자료가 없어요"):
        upload.prepare(SummarizeIn(), NAMES)
    with pytest.raises(UploadProblem, match="5개까지"):
        upload.prepare(SummarizeIn(files=[_file(f"{i}.txt") for i in range(6)]), NAMES)
    with pytest.raises(UploadProblem, match="올릴 수 없는 종류"):
        upload.prepare(SummarizeIn(files=[_file("a.hwp")]), NAMES)
    with pytest.raises(UploadProblem, match="읽지 못했어요"):
        upload.prepare(SummarizeIn(files=[UploadedFile(name="a.txt", data="**")]), NAMES)


def test_image_needs_ack(monkeypatch: pytest.MonkeyPatch) -> None:
    """사진은 글자를 검사할 수 없어 체크가 있어야 보낸다."""
    img = _file("cap.png", mime="image/png")
    with pytest.raises(UploadProblem, match="cap.png"):
        upload.prepare(SummarizeIn(files=[img]), NAMES)
    prep = upload.prepare(SummarizeIn(files=[img], no_customer_ack=True), NAMES)
    assert [a.mime for a in prep.attachments] == ["image/png"] and prep.unchecked == ["cap.png"]


def test_pdf_with_customer_name_sent_as_masked_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """PDF 글자에 고객사 이름이 있으면 원본은 보내지 않고, 이름을 가린 글로만 보낸다."""
    monkeypatch.setattr(upload, "pdf_pages", lambda raw: ["회수 대상 수입업체: B사 / 기준 3mg"])
    calls = _fake(monkeypatch)
    pdf = _file("recall.pdf", mime="application/pdf")
    prep = upload.prepare(SummarizeIn(files=[pdf]), NAMES)
    assert prep.attachments == [] and prep.masked_files == ["recall.pdf"] and prep.unchecked == []
    draft = upload.summarize(SummarizeIn(files=[pdf]), NAMES)
    assert (
        calls[0]["files"] == [] and "B사" not in calls[0]["user"] and "[C002]" in calls[0]["user"]
    )
    assert any("recall.pdf" in w and "가린 글" in w for w in draft.warnings)


def test_pdf_text_checked_scan_needs_ack(monkeypatch: pytest.MonkeyPatch) -> None:
    """글자 있는 PDF는 검사만 하고 원본을 보낸다. 글자 없는 스캔 PDF는 체크가 필요하다."""
    monkeypatch.setattr(upload, "pdf_pages", lambda raw: ["기준 20mg/kg 이하"])
    prep = upload.prepare(SummarizeIn(files=[_file("a.pdf", mime="application/pdf")]), NAMES)
    assert prep.unchecked == [] and prep.texts == ["기준 20mg/kg 이하"]
    assert prep.attachments[0].mime == "application/pdf"
    monkeypatch.setattr(upload, "pdf_pages", lambda raw: [""])
    with pytest.raises(UploadProblem, match="스캔"):
        upload.prepare(SummarizeIn(files=[_file("scan.pdf")]), NAMES)


# ------------------------------------------------------------ 요약


def test_summarize_masks_names_and_adds_source(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake(monkeypatch)
    body = SummarizeIn(
        text="A사 수입 건 관련: 글루텐 기준 20mg/kg 이하",
        files=[_file("note.hwpx", _hwpx("B사 담당 자료"))],
        source_name="식약처 안내",
        source_url="https://www.mfds.go.kr/x",
    )
    draft = upload.summarize(body, NAMES)
    sent = calls[0]["user"]
    assert "A사" not in sent and "B사" not in sent and "[C001]" in sent and "[C002]" in sent
    assert calls[0]["v"] == "tips.v3"
    lines = draft.text.splitlines()
    assert lines[0] == "글루텐 프리 표시 조건" and lines[2] == "2) 기준은 20mg/kg 이하입니다."
    assert lines[-1] == "출처: 식약처 안내 https://www.mfds.go.kr/x"
    assert draft.topic_id == "upload" and draft.by_ai
    assert s3.has_basis(draft.text)  # 메일에 들어가는 팁 모양


def test_summarize_flags_new_numbers_and_missing_link(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake(monkeypatch)
    draft = upload.summarize(SummarizeIn(text="글루텐 프리 기준 안내"), NAMES)
    assert "20mg/kg 이하입니다. (확인 필요)" in draft.text  # 원문에 없는 숫자
    assert draft.text.splitlines()[-1].startswith("출처: (담당자 작성")
    assert any("링크" in w for w in draft.warnings)
    assert not s3.has_basis(draft.text)


def test_summarize_image_warns_numbers_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake(monkeypatch)
    body = SummarizeIn(files=[_file("cap.png", mime="image/png")], no_customer_ack=True)
    draft = upload.summarize(body, NAMES)
    assert len(calls[0]["files"]) == 1
    assert "(확인 필요)" not in draft.text  # 사진은 줄마다 붙이지 않고
    assert any("사진·스캔" in w for w in draft.warnings)  # 한 번만 알린다


def test_summarize_warns_customer_in_output(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake(monkeypatch, {**REPLY, "points": ["[C001] 관련 안내입니다."]})
    draft = upload.summarize(SummarizeIn(text="안내"), NAMES)
    assert "A사 관련 안내입니다." in draft.text  # 되돌린 뒤
    assert any("고객사 이름" in w for w in draft.warnings)


def test_summarize_ai_off_and_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "false")
    get_settings.cache_clear()
    with pytest.raises(UploadProblem) as off:
        upload.summarize(SummarizeIn(text="안내"), NAMES)
    assert off.value.status == 409
    monkeypatch.setenv("LLM_ENABLED", "true")
    get_settings.cache_clear()
    _fake(monkeypatch, llm.AiError("시간 초과"))
    with pytest.raises(UploadProblem) as bad:
        upload.summarize(SummarizeIn(text="안내"), NAMES)
    assert bad.value.status == 502 and "시간 초과" in str(bad.value)


def test_summarize_endpoint(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    get_settings.cache_clear()
    _fake(monkeypatch)
    run = client.post(
        "/api/core/runs", json={"reference_date": "2026-11-25"}, headers=auth_headers
    ).json()["id"]
    url = f"/api/b2/runs/{run}/tips/summarize?source=sample"
    ok = client.post(url, json={"text": "글루텐 기준 20mg/kg"}, headers=auth_headers)
    assert ok.status_code == 200 and ok.json()["topic_id"] == "upload"
    img = {"files": [{"name": "c.png", "mime": "image/png", "data": _b64(b"x")}]}
    need = client.post(url, json=img, headers=auth_headers)
    assert need.status_code == 400 and "체크" in need.json()["detail"]
    gone = client.post("/api/b2/runs/999/tips/summarize", json={"text": "x"}, headers=auth_headers)
    assert gone.status_code == 404


def test_pdf_text_real_blank_pdf() -> None:
    """진짜 pypdf로 읽기: 글자 없는 PDF는 빈 글(= 스캔처럼 체크 필요)."""
    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    assert upload.pdf_text(buf.getvalue()) == ""


def test_llm_file_parts() -> None:
    """AI 회사마다 파일 보내는 모양: GPT는 file/image_url, Claude는 document/image."""
    files = [
        llm.Attachment(name="a.pdf", mime="application/pdf", data="QQ=="),
        llm.Attachment(name="b.png", mime="image/png", data="Qg=="),
    ]
    gpt = llm._openai_content("글", files)
    assert isinstance(gpt, list)
    assert gpt[0]["file"]["file_data"] == "data:application/pdf;base64,QQ=="
    assert gpt[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert gpt[2] == {"type": "text", "text": "글"}
    claude = llm._anthropic_content("글", files)
    assert isinstance(claude, list)
    assert [p["type"] for p in claude] == ["document", "image", "text"]
    assert llm._openai_content("글", []) == "글"


# ------------------------------------------------------------ #147 리뷰: 띄어쓰기 낀 이름·스캔 쪽


def test_pdf_name_with_space_or_newline_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    """PDF 글에서 이름 중간이 벌어져도(띄어쓰기·줄바꿈) 원본은 안 보내고 가린 글로 보낸다."""
    for broken in ("회수 대상: B 사 / 기준 3mg", "회수 대상: B\n사 / 기준 3mg"):
        monkeypatch.setattr(upload, "pdf_pages", lambda raw, b=broken: [b])
        calls = _fake(monkeypatch)
        pdf = _file("recall.pdf", mime="application/pdf")
        prep = upload.prepare(SummarizeIn(files=[pdf]), NAMES)
        assert prep.attachments == [] and prep.masked_files == ["recall.pdf"]
        upload.summarize(SummarizeIn(files=[pdf]), NAMES)
        sent = calls[0]["user"]
        assert calls[0]["files"] == [] and "[C002]" in sent
        assert not upload.leaked_loose(sent.replace("[C002]", ""), NAMES)


def test_pdf_with_blank_page_needs_ack(monkeypatch: pytest.MonkeyPatch) -> None:
    """글자 있는 쪽 + 글자 없는(스캔) 쪽이 섞인 PDF는 체크가 있어야 원본을 보낸다."""
    monkeypatch.setattr(upload, "pdf_pages", lambda raw: ["기준 20mg/kg 이하", ""])
    pdf = _file("mixed.pdf", mime="application/pdf")
    with pytest.raises(UploadProblem, match="mixed.pdf"):
        upload.prepare(SummarizeIn(files=[pdf]), NAMES)
    prep = upload.prepare(SummarizeIn(files=[pdf], no_customer_ack=True), NAMES)
    assert prep.unchecked == ["mixed.pdf"] and prep.attachments[0].name == "mixed.pdf"


def test_pasted_text_with_spaced_name_is_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    """붙여넣은 글의 'A 사'도 가려서 보낸다."""
    calls = _fake(monkeypatch)
    upload.summarize(SummarizeIn(text="A 사 수입 제품 회수 안내"), NAMES)
    assert "[C001]" in calls[0]["user"] and "A 사" not in calls[0]["user"]


def test_loose_helpers() -> None:
    assert upload.leaked_loose("b\n사 안내", NAMES)
    assert not upload.leaked_loose("일반 안내", NAMES)
    assert upload.mask_loose("A 사와 B\n사", NAMES) == "[C001]와 [C002]"
    assert upload.mask_loose("일반 안내", {}) == "일반 안내"
