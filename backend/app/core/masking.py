"""고객사명 가리기·되돌리기 (C-03). LLM으로 보내기 전 반드시 거친다.

쓰는 순서 (AGENTS.md 7장 4):
    names = {"C001": "<실제 이름>", ...}       # 가명 ID → 실제 이름 (드라이브·로컬에서 읽은 값)
    masked = masking.mask(text, names)         # 실제 이름 → [C001]
    out = llm.call_json(system, masked, ...)   # LLM은 가명 ID만 본다
    shown = masking.unmask(out_text, names)    # [C001] → 실제 이름 (화면 표시용)

- 실제 이름은 이 모듈이 저장하거나 로그에 남기지 않는다.
- 긴 이름부터 바꾼다("A사 물산"이 "A사"보다 먼저). 영문은 대소문자를 가리지 않는다.
- 한 고객사에 별칭(영문명·약칭)이 여러 개면 names 값에 목록으로 준다.
- 페르소나("(…) 용기 회사")는 화면 표시용이라 여기 넣지 않는다. LLM·Supabase·메일에 보내지 않는다.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

NameMap = Mapping[str, str | Sequence[str]]
"""가명 ID → 실제 이름 하나 또는 별칭 목록."""

_TOKEN = re.compile(r"\[(C\d{3,})\]")


def token(customer_id: str) -> str:
    """가명 ID를 본문에 넣는 모양. 예: C001 → [C001]."""
    return f"[{customer_id}]"


def _pairs(names: NameMap) -> list[tuple[str, str]]:
    """(실제 이름, 가명 ID) 목록. 긴 이름부터, 빈 이름은 뺀다."""
    pairs: list[tuple[str, str]] = []
    for cid, value in names.items():
        aliases = [value] if isinstance(value, str) else list(value)
        for alias in aliases:
            alias = (alias or "").strip()
            if alias:
                pairs.append((alias, cid))
    pairs.sort(key=lambda p: len(p[0]), reverse=True)
    return pairs


def mask(text: str, names: NameMap) -> str:
    """본문 안의 실제 고객사 이름을 [가명 ID]로 바꾼다."""
    if not text:
        return text
    pairs = _pairs(names)
    if not pairs:
        return text
    lookup = {alias.casefold(): cid for alias, cid in pairs}
    pattern = re.compile("|".join(re.escape(a) for a, _ in pairs), re.IGNORECASE)
    return pattern.sub(lambda m: token(lookup[m.group(0).casefold()]), text)


def unmask(text: str, names: NameMap) -> str:
    """[가명 ID]를 실제 이름(별칭이 여럿이면 첫 번째)으로 되돌린다. 모르는 ID는 그대로 둔다."""
    if not text:
        return text

    def _back(m: re.Match[str]) -> str:
        value = names.get(m.group(1))
        if value is None:
            return m.group(0)
        first = value if isinstance(value, str) else next(iter(value), "")
        return first or m.group(0)

    return _TOKEN.sub(_back, text)


def mask_data(data: Any, names: NameMap) -> Any:
    """dict·list 안의 문자열을 모두 가린다(LLM에 JSON으로 보낼 때). 원본은 바꾸지 않는다."""
    if isinstance(data, str):
        return mask(data, names)
    if isinstance(data, Mapping):
        return {k: mask_data(v, names) for k, v in data.items()}
    if isinstance(data, list | tuple):
        return [mask_data(v, names) for v in data]
    return data


def unmask_data(data: Any, names: NameMap) -> Any:
    """LLM이 돌려준 dict·list 안의 [가명 ID]를 되돌린다."""
    if isinstance(data, str):
        return unmask(data, names)
    if isinstance(data, Mapping):
        return {k: unmask_data(v, names) for k, v in data.items()}
    if isinstance(data, list | tuple):
        return [unmask_data(v, names) for v in data]
    return data


def leaked(text: str, names: NameMap) -> list[str]:
    """본문에 남은 실제 이름의 가명 ID 목록(보내기 전 마지막 확인용). 이름은 돌려주지 않는다."""
    if not text:
        return []
    folded = text.casefold()
    found: list[str] = []
    for alias, cid in _pairs(names):
        if alias.casefold() in folded and cid not in found:
            found.append(cid)
    return found
