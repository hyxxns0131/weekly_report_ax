"""B2-07 'AI활용 주간 검역 정보 만들기' (SAMC 12/10 답 [4]-2).

담당자가 글·PDF·캡처 사진·hwpx·텍스트 파일을 올리고 [요약하기]를 누르면, AI가 페르소나(tips.v3)로
'주간 검역 정보 안내' 모양(제목 → 1) 2) … → # 참고 → 끝맺음)으로 쓴다. 출처 줄은 담당자가 적은 값을
코드가 붙인다 (AI가 쓰지 않음). 초안은 저장하지 않는다. 올린 파일도 저장하지 않는다.

고객사 이름 지키기 (AGENTS.md 0-3, 7장 4):
- 글·텍스트·hwpx: 글자를 꺼내 가린 뒤 보낸다 (이름 중간에 띄어쓰기·줄바꿈이 끼어도 가린다).
- PDF: pypdf로 글자를 꺼내 검사한다. 고객사 이름이 없으면 원본 PDF를 보낸다(표 모양이 살아 있어
  요약이 정확하다). 이름이 있으면 원본은 보내지 않고, 꺼낸 글에서 이름을 가려 글로만 보낸다
  (예: 우리 고객사가 회수 대상으로 나온 공개 회수 보도자료도 요약할 수 있게, 12/10 KHW).
- 사진·글자 없는(스캔) PDF·글자 없는 쪽이 있는 PDF: 검사할 수 없어 담당자가
  "고객사 이름이 없는 자료"라고 체크해야 보낸다 (#147 리뷰: 일부 쪽만 스캔인 PDF도).
- 파일 이름도 가린다. AI 결과에 고객사 이름이 있으면 경고한다.
"""

import base64
import binascii
import io
import re
import zipfile
from typing import Any

from pydantic import BaseModel, Field, ValidationError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.b2_mail.report.past import UPLOAD_TOPIC  # 저장한 팁의 tip_topic (지난 안내 [AI 요약])
from app.b2_mail.tips.topics import config
from app.b2_mail.tips.writer import (
    NUMBER,
    AiTip,
    TipDraft,
    _flag_numbers,
    _prompt,
    compose,
)
from app.core import llm, masking
from app.core.config import get_settings

MAX_FILES = 5
MAX_BYTES = 10 * 1024 * 1024  # 파일 하나 10MB
MAX_TEXT = 60_000  # AI에 보내는 글자 수 (넘으면 자른다)
SEND_AS_FILE = {"application/pdf", "image/png", "image/jpeg", "image/webp", "image/gif"}
TEXT_SUFFIX = (".txt", ".md", ".csv")
HWPX_SUFFIX = ".hwpx"
_TAG = re.compile(r"<[^>]+>")
_PARA_END = re.compile(r"</hp:p>")
_SPACE = re.compile(r"\s+")


class UploadedFile(BaseModel):
    name: str = Field(max_length=200)
    mime: str = ""
    data: str  # base64 (화면이 FileReader로 읽은 값, data: 머리 없이)


class SummarizeIn(BaseModel):
    text: str = ""  # 붙여넣은 글
    files: list[UploadedFile] = Field(default_factory=list)
    source_name: str = ""  # 자료 이름 (예: 식약처 보도자료 '…')
    source_url: str = ""  # 자료 링크 (없으면 메일에서 근거 없는 팁으로 빠진다)
    no_customer_ack: bool = False  # 사진·스캔 PDF: "고객사 이름이 없는 자료예요" 체크


class UploadProblem(Exception):
    """담당자에게 그대로 보여 줄 문제 (router가 400/409/502로 돌려준다)."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


class _Prepared(BaseModel):
    texts: list[str]  # 원래 글 (숫자 대조용, 가리기 전)
    attachments: list[llm.Attachment]
    unchecked: list[str]  # 글자를 검사하지 못한 파일 이름 (사진·스캔 PDF)
    masked_files: list[str] = []  # 고객사 이름이 있어 원본 대신 가린 글로 보낸 PDF


def _texts() -> dict[str, str]:
    texts: dict[str, str] = config()["upload"]["texts"]
    return texts


def _decode(f: UploadedFile) -> bytes:
    t = _texts()
    try:
        raw = base64.b64decode(f.data, validate=True)
    except (binascii.Error, ValueError) as e:
        raise UploadProblem(t["bad_file"].format(name=f.name)) from e
    if len(raw) > MAX_BYTES:
        raise UploadProblem(t["too_big"].format(name=f.name, mb=MAX_BYTES // (1024 * 1024)))
    return raw


def _mime(f: UploadedFile) -> str:
    """화면이 준 종류가 비어 있으면 이름 끝으로 고른다."""
    name = f.name.lower()
    if f.mime:
        return f.mime.lower()
    if name.endswith(".pdf"):
        return "application/pdf"
    if name.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
        ext = name.rsplit(".", 1)[1]
        return f"image/{'jpeg' if ext == 'jpg' else ext}"
    return ""


def hwpx_text(raw: bytes) -> str:
    """hwpx(한글 문서, zip + xml)의 본문 글자. 문단마다 줄을 바꾼다."""
    out: list[str] = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        sections = sorted(n for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n))
        for n in sections:
            xml = z.read(n).decode("utf-8", errors="ignore")
            for para in _PARA_END.split(xml):
                line = _TAG.sub("", para).strip()
                if line:
                    out.append(line)
    return "\n".join(out)


def pdf_pages(raw: bytes) -> list[str]:
    """PDF 쪽마다의 글자 (글자 층이 없는 스캔 쪽은 빈 글)."""
    reader = PdfReader(io.BytesIO(raw))
    return [(page.extract_text() or "").strip() for page in reader.pages]


def pdf_text(raw: bytes) -> str:
    """PDF의 글자 (글자 층이 없는 스캔 PDF면 빈 글)."""
    return "\n".join(pdf_pages(raw)).strip()


def _aliases(names: masking.NameMap) -> list[tuple[str, str]]:
    """(띄어쓰기 뺀 실제 이름, 가명 ID) 목록. 긴 이름부터."""
    pairs: list[tuple[str, str]] = []
    for cid, value in names.items():
        for alias in [value] if isinstance(value, str) else list(value):
            squashed = _SPACE.sub("", alias or "")
            if squashed:
                pairs.append((squashed, cid))
    pairs.sort(key=lambda p: len(p[0]), reverse=True)
    return pairs


def leaked_loose(text: str, names: masking.NameMap) -> bool:
    """이름 글자 사이에 띄어쓰기·줄바꿈이 끼어 있어도 고객사 이름을 찾는다.

    PDF에서 꺼낸 한글은 "A 사", "A\\n사"처럼 이름 중간이 벌어지는 일이 흔하다 (#147 리뷰, 12/10).
    """
    folded = _SPACE.sub("", text).casefold()
    return any(alias.casefold() in folded for alias, _ in _aliases(names))


def mask_loose(text: str, names: masking.NameMap) -> str:
    """masking.mask()처럼 가리되, 이름 글자 사이의 띄어쓰기·줄바꿈도 같은 이름으로 본다."""
    for alias, cid in _aliases(names):
        pattern = r"\s*".join(re.escape(c) for c in alias)
        text = re.sub(pattern, masking.token(cid), text, flags=re.IGNORECASE)
    return text


def prepare(body: SummarizeIn, names: masking.NameMap) -> _Prepared:
    """올린 것을 검사해 AI에 보낼 글·파일로 나눈다. 문제가 있으면 UploadProblem."""
    t = _texts()
    if len(body.files) > MAX_FILES:
        raise UploadProblem(t["too_many"].format(max=MAX_FILES))
    texts = [body.text.strip()] if body.text.strip() else []
    attachments: list[llm.Attachment] = []
    unchecked: list[str] = []
    masked_files: list[str] = []
    for f in body.files:
        raw = _decode(f)
        mime, lower = _mime(f), f.name.lower()
        if lower.endswith(HWPX_SUFFIX):
            try:
                texts.append(hwpx_text(raw))
            except (zipfile.BadZipFile, KeyError) as e:
                raise UploadProblem(t["bad_file"].format(name=f.name)) from e
        elif lower.endswith(TEXT_SUFFIX) or mime.startswith("text/"):
            texts.append(raw.decode("utf-8", errors="replace"))
        elif mime == "application/pdf":
            try:
                pages = pdf_pages(raw)
            except (PdfReadError, ValueError) as e:
                raise UploadProblem(t["bad_file"].format(name=f.name)) from e
            found = "\n".join(pages).strip()
            # 이름 중간에 띄어쓰기·줄바꿈이 끼어도 찾는다 (#147 리뷰)
            if found and leaked_loose(found, names):
                texts.append(found)  # _user()에서 가려 보낸다. 원본 PDF는 보내지 않는다
                masked_files.append(f.name)
                continue
            if found:
                texts.append(found)  # 숫자 대조용 (보내는 것은 원본 PDF)
            # 글자 없는 쪽(스캔)이 한 쪽이라도 있으면 그 쪽은 검사하지 못했으니 담당자 체크를 받는다
            if not pages or any(not p for p in pages):
                unchecked.append(f.name)
            attachments.append(llm.Attachment(name=f.name, mime=mime, data=f.data))
        elif mime in SEND_AS_FILE:
            unchecked.append(f.name)
            attachments.append(llm.Attachment(name=f.name, mime=mime, data=f.data))
        else:
            raise UploadProblem(t["bad_type"].format(name=f.name))
    if not texts and not attachments:
        raise UploadProblem(t["empty"])
    if unchecked and not body.no_customer_ack:
        raise UploadProblem(t["need_ack"].format(names=", ".join(unchecked)))
    return _Prepared(
        texts=texts, attachments=attachments, unchecked=unchecked, masked_files=masked_files
    )


def _user(prep: _Prepared, names: masking.NameMap, cfg: dict[str, Any]) -> str:
    joined = mask_loose("\n\n".join(prep.texts), names)[:MAX_TEXT]
    files = ", ".join(mask_loose(a.name, names) for a in prep.attachments)
    parts = [
        f"문장 수: {cfg['max_points']}개 이하, 참고: {cfg['max_notes']}개 이하",
        f"함께 보낸 파일: {files}" if files else "함께 보낸 파일: 없음",
        f"올린 자료의 글:\n{joined}" if joined else "올린 자료의 글: 없음 (파일만 있음)",
    ]
    return "\n".join(parts)


def _basis(body: SummarizeIn) -> tuple[list[str], list[str]]:
    """출처 줄과 경고. 링크가 없으면 section3_tip.has_basis가 메일에서 빼므로 미리 알린다."""
    t = _texts()
    name, url = body.source_name.strip(), body.source_url.strip()
    if url.startswith(("http://", "https://")):
        return [f"출처: {name or t['source_default']} {url}"], []
    if name:
        return [f"출처: {name}"], [t["warn_no_link"]]
    return [t["source_placeholder"]], [t["warn_no_link"]]


def summarize(body: SummarizeIn, names: masking.NameMap) -> TipDraft:
    """올린 자료로 '주간 검역 정보 안내' 초안을 만든다. 저장하지 않는다."""
    cfg = config()
    t = _texts()
    prep = prepare(body, names)
    if not get_settings().llm_enabled:
        raise UploadProblem(t["ai_off"], status=409)
    version: str = cfg["upload"]["prompt"]
    system, user = _prompt(version), _user(prep, names, cfg)
    # 마지막 확인 (가리기 뒤에도 남았으면 보내지 않음, 띄어쓰기 낀 이름도)
    if masking.leaked(user, names) or leaked_loose(user, names):
        raise UploadProblem(t["customer_in_file"].format(name=t["pasted"]))
    tip: AiTip | None = None
    try:
        for _ in range(2):  # 형식이 틀리면 1번만 다시 부른다 (AGENTS.md 7장 2)
            try:
                data = llm.call_json(system, user, version, 2000, prep.attachments)
                tip = AiTip.model_validate(masking.unmask_data(data, names))
                break
            except ValidationError:
                continue
    except llm.AiError as e:
        raise UploadProblem(t["ai_failed"].format(reason=e), status=502) from e
    if tip is None:
        raise UploadProblem(t["ai_failed"].format(reason=t["ai_format"]), status=502)

    points = tip.points[: cfg["max_points"]]
    notes = tip.notes[: cfg["max_notes"]]
    body_text = compose(tip.title, points, notes, tip.closing, [])
    warnings = [t["warn_check"]]
    if prep.masked_files:
        warnings.append(t["warn_pdf_masked"].format(names=", ".join(prep.masked_files)))
    if prep.unchecked:
        # 사진·스캔은 숫자를 대조할 원문 글자가 없다: 줄마다 붙이지 않고 한 번만 알린다
        if NUMBER.search(body_text):
            warnings.append(t["warn_numbers_scan"])
    else:
        numbering = " ".join(str(n) for n in range(1, len(points) + 1))
        source = "\n".join([*prep.texts, numbering])
        body_text, flagged = _flag_numbers(body_text, source, config()["texts"]["warn_number"])
        warnings += flagged
    if masking.leaked(body_text, names):
        warnings.append(t["warn_customer_out"])
    basis, more = _basis(body)
    return TipDraft(
        topic_id=UPLOAD_TOPIC,
        text="\n".join([body_text, *basis]),
        by_ai=True,
        prompt_version=version,
        # 같은 경고는 한 번만 (12/12: 게시판 글처럼 같은 숫자가 여러 번 나오면 겹쳤다)
        warnings=list(dict.fromkeys(warnings + more)),
    )
