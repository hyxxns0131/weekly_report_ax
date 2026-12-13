"""B1-13 법령 개정·식약처 공문 AI 요약 (LSH, 12-03 사용자 요청).

/collect 확인 화면에서 법령 개정과 식약처 공고·공문 카드의 "공지 내용" 아래에 AI 요약을 보인다.
- 원문은 그대로 두고 요약만 따로 둔다. 요약은 공개 원문만 쓰므로
  data/b1_summaries.json(커밋 안 함)에 원문 지문(src)과 함께 저장하고, 원문이 바뀌면 다시 만든다.
- LLM은 core/llm.call_json만 쓰고, 보내기 전 masking.mask를 거친다(AGENTS.md 7장 1·4).
- 결과 형식이 틀리면 1회만 다시 묻는다. AI가 꺼졌거나 실패하면 원문 발췌(by="excerpt")로 둔다.
- 요약에 원문에 없는 숫자가 있으면 unverified_numbers에 남겨 화면에 경고한다(7장 6).
- 무관 항목·부적합·검사지시는 요약하지 않는다(토큰 비용).
"""

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.b1_select.classify.by_customer import TARGET
from app.b1_select.match.customers import names
from app.b1_select.result import clean_articles
from app.core import llm, masking
from app.core.config import get_settings
from app.core.schema import Category, Label, RawItem
from app.core.storage import repo

PROMPT = "law_summary.v2"  # 12-09: 대상 제품·조건 초안 추가
PROMPT_FILE = Path(__file__).resolve().parents[3] / "prompts" / "b1" / f"{PROMPT}.md"
NOTICE_SOURCES = {"mfds_notice", "gmail_inbox", "impfood_law_policy"}
NOTICE_CATEGORIES = {Category.law_change, Category.policy_news}
MAX_SOURCE = 6000
EXCERPT = 300
NUMBER = re.compile(r"\d[\d.,-]*\d|\d")
COMMENT = re.compile(r"<!--.*?-->", re.S)


Scope = Literal["named", "all", "unclear"]


class Summary(BaseModel):
    text: str
    by: Literal["ai", "excerpt"]
    prompt_version: str | None = None
    unverified_numbers: list[str] = []
    src: str = ""  # 원문 지문. 바뀌면 다시 만든다
    # 대상 제품·조건 초안 (12-08 기업 피드백, v2). 원문에 근거가 없으면 unclear("확인 필요")
    target_scope: Scope = "unclear"
    target_products: str = ""
    target_evidence: str = ""  # 판단 근거 원문 문장 (원문에 실제로 있는 것만 남긴다)
    conditions: str = ""


class _Target(BaseModel):
    scope: Scope = "unclear"
    products: str = ""
    evidence: str = ""


class _Out(BaseModel):
    summary: str = Field(min_length=1)
    target: _Target = Field(default_factory=_Target)
    conditions: str = ""


def _file() -> Path:
    return get_settings().data_dir / "b1_summaries.json"


def _load() -> dict[str, Summary]:
    try:
        raw = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out: dict[str, Summary] = {}
    for k, v in raw.items():
        try:
            out[k] = Summary.model_validate(v)
        except ValidationError:
            continue
    return out


def _save(data: dict[str, Summary]) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    body = {k: v.model_dump() for k, v in data.items()}
    f.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")


def _fingerprint(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _is_notice(raw: RawItem) -> bool:
    sel = repo.get_selection(raw.id)
    if sel is None:
        return False
    label = sel.final_label or sel.ai_label
    category = sel.final_category or sel.ai_category
    if label == Label.irrelevant or category in TARGET:
        return False
    return category in NOTICE_CATEGORIES or raw.source in NOTICE_SOURCES


def targets(run_id: int) -> dict[str, str]:
    """요약할 것: {id: 원문}. 법령은 law id, 공문은 원문 항목 id."""
    out: dict[str, str] = {}
    for law in repo.list_law(run_id):
        parts = [
            f"{law.law_name or ''} {law.change_type or ''}".strip(),
            f"제개정 이유: {law.ai_summary}" if law.ai_summary else "",
            f"조문: {clean_articles(law.articles)}" if law.articles else "",
        ]
        out[law.id] = "\n".join(p for p in parts if p)[:MAX_SOURCE]
    for raw in repo.list_raw(run_id):
        if _is_notice(raw):
            out[raw.id] = f"{raw.title}\n{raw.body}".strip()[:MAX_SOURCE]
    return out


def excerpt(text: str) -> str:
    s = re.sub(r"\s+", " ", text).strip()
    return s if len(s) <= EXCERPT else s[:EXCERPT] + "…"


def unverified(summary: str, source: str) -> list[str]:
    plain = source.replace(",", "")
    seen: list[str] = []
    for n in NUMBER.findall(summary):
        if n.replace(",", "") not in plain and n not in seen:
            seen.append(n)
    return seen


def _system() -> str:
    return COMMENT.sub("", PROMPT_FILE.read_text(encoding="utf-8")).strip()


def _squash(s: str) -> str:
    """글자·숫자만 남긴다 (띄어쓰기·「」·문장부호 차이는 보지 않는다)."""
    return re.sub(r"[\W_]+", "", s)


EVIDENCE_MIN = 0.8  # 근거 문장의 80% 이상이 원문에 그대로 이어져 있어야 한다


def _quoted(evidence: str, source: str) -> bool:
    """근거 문장이 원문에 있는가. AI가 '1)'을 '2)'로 옮기는 정도의 차이는 넘어간다 (12-09)."""
    ev, src = _squash(evidence), _squash(source)
    if not ev:
        return False
    if ev in src:
        return True
    m = SequenceMatcher(None, src, ev, autojunk=False).find_longest_match(0, len(src), 0, len(ev))
    return m.size >= len(ev) * EVIDENCE_MIN


def checked_target(t: _Target, source: str) -> _Target:
    """근거 문장이 원문에 없으면 '확인 필요'(unclear)로 내린다 (AGENTS 0-6).
    대상 제품도 원문에 나온 말만 남긴다. AI가 기억으로 품목을 채운 경우를 막는다."""
    if t.scope == "unclear":
        return _Target()
    ev = t.evidence.strip()
    if not _quoted(ev, source):
        return _Target()
    if t.scope == "all":
        return _Target(scope="all", products="식품 전반", evidence=ev)
    src = _squash(source)
    names = [x.strip() for x in re.split(r"[,，、·/]", t.products) if x.strip()]
    kept = [x for x in names if _squash(x) and _squash(x) in src]
    if not kept:
        return _Target()
    return _Target(scope="named", products=", ".join(kept), evidence=ev)


def summarize_text(text: str, name_map: dict[str, str]) -> Summary:
    src = _fingerprint(text)
    masked = masking.mask(text, name_map)
    for _ in range(2):  # 형식 오류면 1회만 다시
        try:
            out = _Out.model_validate(llm.call_json(_system(), masked, PROMPT, 800))
        except ValidationError:
            continue
        except llm.AiError:
            break
        summary = masking.unmask(out.summary.strip(), name_map)
        target = checked_target(
            _Target(
                scope=out.target.scope,
                products=masking.unmask(out.target.products, name_map),
                evidence=masking.unmask(out.target.evidence, name_map),
            ),
            text,
        )
        conditions = masking.unmask(out.conditions.strip(), name_map)
        return Summary(
            text=summary,
            by="ai",
            prompt_version=PROMPT,
            unverified_numbers=unverified(f"{summary}\n{conditions}", text),
            src=src,
            target_scope=target.scope,
            target_products=target.products,
            target_evidence=target.evidence,
            conditions=conditions,
        )
    return Summary(text=excerpt(text), by="excerpt", src=src)


def get(item_id: str) -> Summary | None:
    """저장된 요약 하나 (없으면 None). 법령 판정이 대상 제품을 볼 때 쓴다."""
    return _load().get(item_id)


def cached(run_id: int) -> dict[str, Summary]:
    store = _load()
    return {k: store[k] for k in targets(run_id) if k in store}


def build(run_id: int) -> dict[str, Summary]:
    """없거나 원문이 바뀐 요약을 만든다. AI가 켜져 있으면 발췌로 남은 것도 다시 시도."""
    store = _load()
    todo = {
        k: text
        for k, text in targets(run_id).items()
        if k not in store
        or store[k].src != _fingerprint(text)
        or (store[k].by == "excerpt" and get_settings().llm_enabled)
        # 예전 프롬프트(v1)로 만든 요약은 대상 제품·조건이 없어 한 번 다시 만든다
        or (store[k].by == "ai" and store[k].prompt_version != PROMPT)
    }
    if todo:
        name_map = names()
        with ThreadPoolExecutor(max_workers=4) as pool:
            made = pool.map(lambda t: summarize_text(t, name_map), todo.values())
            done = dict(zip(todo, made, strict=True))
        store.update(done)
        _save(store)
    return cached(run_id)
