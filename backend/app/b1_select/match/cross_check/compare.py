"""두 AI 답 비교.

- 비교하는 칸: is_target, 고객사마다 related. 근거(reason)는 비교하지 않는다.
- 한쪽이라도 실패(접속·형식 오류)면 "확인 못 함". 같다고 치지 않는다.
"""

from typing import Literal

from pydantic import BaseModel

from app.b1_select.match.cross_check.ask import AiAnswer, Reply

Verdict = Literal["agree_related", "agree_unrelated", "split", "failed"]


class CustomerVerdict(BaseModel):
    customer_id: str
    verdict: Verdict
    openai_reason: str = ""
    claude_reason: str = ""
    openai_related: bool | None = None
    claude_related: bool | None = None


class TargetVerdict(BaseModel):
    verdict: Literal["agree_target", "agree_not_target", "split", "failed"]
    openai_reason: str = ""
    claude_reason: str = ""


def failed(replies: dict[str, Reply]) -> bool:
    return any(r.answer is None for r in replies.values())


def _by_id(a: AiAnswer) -> dict[str, tuple[bool, str]]:
    return {c.customer_id: (c.related, c.reason) for c in a.customers}


def same(replies: dict[str, Reply]) -> bool:
    """두 답이 비교 칸에서 모두 같은지. 실패가 있으면 False."""
    if failed(replies):
        return False
    a, b = replies["openai"].answer, replies["claude"].answer
    assert a is not None and b is not None
    if a.is_target != b.is_target:
        return False
    x, y = _by_id(a), _by_id(b)
    return all(x[k][0] == y.get(k, (None,))[0] for k in x)


def customers(replies: dict[str, Reply], ids: list[str]) -> list[CustomerVerdict]:
    if failed(replies):
        return [CustomerVerdict(customer_id=i, verdict="failed") for i in ids]
    a, b = replies["openai"].answer, replies["claude"].answer
    assert a is not None and b is not None
    x, y = _by_id(a), _by_id(b)
    out = []
    for i in ids:
        (ra, wa), (rb, wb) = x[i], y[i]
        if ra and rb:
            v: Verdict = "agree_related"
        elif not ra and not rb:
            v = "agree_unrelated"
        else:
            v = "split"
        out.append(
            CustomerVerdict(
                customer_id=i,
                verdict=v,
                openai_reason=wa,
                claude_reason=wb,
                openai_related=ra,
                claude_related=rb,
            )
        )
    return out


def target(replies: dict[str, Reply]) -> TargetVerdict:
    if failed(replies):
        return TargetVerdict(verdict="failed")
    a, b = replies["openai"].answer, replies["claude"].answer
    assert a is not None and b is not None
    if a.is_target and b.is_target:
        v = "agree_target"
    elif not a.is_target and not b.is_target:
        v = "agree_not_target"
    else:
        v = "split"
    return TargetVerdict(verdict=v, openai_reason=a.target_reason, claude_reason=b.target_reason)
