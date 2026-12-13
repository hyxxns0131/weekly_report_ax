"""두 회사(OpenAI·Claude)를 같은 입력·같은 프롬프트로 부르고 답을 검사한다.

- 호출은 core/llm.call_json(provider=...)만 쓴다 (AGENTS.md 7장 1).
  고객사 이름은 masking으로 가린다.
- 답 검사: 칸이 다 있는지, 보낸 고객사를 모두 한 번씩 답했는지, 없는 ID가 없는지.
  틀리면 1번만 다시 묻고, 또 틀리면 그 회사는 "형식 오류" (7장 2).
- 접속 실패는 최대 2번 다시 부른다. AI 꺼짐·키 없음은 다시 부르지 않는다.
- 근거 인용(evidence_quote)이 원문에 없으면 답은 쓰되 경고를 남긴다.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.core import llm, masking
from app.core.config import REPO_ROOT

PROVIDERS: tuple[llm.Provider, ...] = ("openai", "claude")
PROMPTS = REPO_ROOT / "backend" / "prompts" / "b1"
NET_RETRY = 2
NO_RETRY = ("꺼져", "키나 모델")


class AiCustomer(BaseModel):
    customer_id: str
    related: bool
    reason: str = ""
    evidence_quote: str = ""


class AiAnswer(BaseModel):
    is_target: bool
    target_reason: str = ""
    customers: list[AiCustomer] = Field(default_factory=list)


class Reply(BaseModel):
    """한 회사의 한 번 답. answer가 None이면 실패(error에 이유)."""

    provider: str
    model: str = ""
    answer: AiAnswer | None = None
    error: str = ""
    warnings: list[str] = Field(default_factory=list)
    ms: int = 0


def _prompt(name: str, version: str) -> str:
    return (PROMPTS / f"{name}.{version.split('.')[-1]}.md").read_text(encoding="utf-8")


def system_text(version: str, reask: bool) -> str:
    base = _prompt("match_assist", version)
    return base + ("\n" + _prompt("match_assist_reask", version) if reask else "")


def check(answer: AiAnswer, sent: list[str]) -> None:
    """보낸 고객사를 모두 한 번씩 답했는지. 틀리면 ValueError."""
    got = [c.customer_id for c in answer.customers]
    if sorted(got) != sorted(sent):
        raise ValueError("고객사 답이 보낸 목록과 다름")


def _squash(s: str) -> str:
    return "".join(s.split())


def quote_warnings(answer: AiAnswer, source: str) -> list[str]:
    text = _squash(source)
    return [
        f"{c.customer_id} 근거 인용이 원문에 없음"
        for c in answer.customers
        if c.evidence_quote and _squash(c.evidence_quote) not in text
    ]


def _call(provider: llm.Provider, system: str, user: str, version: str, temp: float | None) -> Any:
    last: llm.AiError | None = None
    for _ in range(NET_RETRY + 1):
        try:
            return llm.call_json(
                system, user, version, max_tokens=2000, provider=provider, temperature=temp
            )
        except llm.AiError as e:
            last = e
            if any(w in str(e) for w in NO_RETRY) or "형식" in str(e):
                break
    raise last or llm.AiError("AI를 부르지 못했습니다")


def ask_one(
    provider: llm.Provider,
    user: str,
    sent: list[str],
    source: str,
    version: str,
    temp: float | None,
    reask: bool = False,
) -> Reply:
    import time

    start = time.monotonic()
    reply = Reply(provider=provider, model=llm.model_for(provider))
    system = system_text(version, reask)
    for _ in range(2):  # 형식이 틀리면 1번만 다시
        try:
            answer = AiAnswer.model_validate(_call(provider, system, user, version, temp))
            check(answer, sent)
        except (ValidationError, ValueError) as e:
            what = "칸이 틀림" if isinstance(e, ValidationError) else str(e)
            reply.error = f"형식 오류: {what}"
            continue
        except llm.AiError as e:
            reply.error = str(e)
            break
        reply.answer, reply.error = answer, ""
        reply.warnings = quote_warnings(answer, source)
        break
    reply.ms = int((time.monotonic() - start) * 1000)
    return reply


def user_text(data: dict[str, Any], names: masking.NameMap) -> str:
    return masking.mask(json.dumps(data, ensure_ascii=False), names)


def ask_both(
    data: dict[str, Any],
    names: masking.NameMap,
    sent: list[str],
    source: str,
    version: str,
    temp: float | None,
) -> dict[str, Reply]:
    """두 회사를 동시에 부른다."""
    user = user_text(data, names)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {p: pool.submit(ask_one, p, user, sent, source, version, temp) for p in PROVIDERS}
        return {p: f.result() for p, f in futs.items()}


def reask_both(
    data: dict[str, Any],
    first: dict[str, Reply],
    names: masking.NameMap,
    sent: list[str],
    source: str,
    version: str,
    temp: float | None,
) -> dict[str, Reply]:
    """두 답이 다를 때 한 번만: 각 회사에 상대 답과 근거를 보여 주고 다시 묻는다."""
    other = {"openai": "claude", "claude": "openai"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {}
        for p in PROVIDERS:
            theirs = first[other[p]].answer
            payload = {**data, "other_answer": theirs.model_dump() if theirs else None}
            user = user_text(payload, names)
            futs[p] = pool.submit(ask_one, p, user, sent, source, version, temp, True)
        return {p: f.result() for p, f in futs.items()}
