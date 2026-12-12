"""보고서 자동 생성: 메일 초안 경고를 AI가 정리해 바로 보낼 수 있게 (KHS, 12-10 사용자 요청).

자동 탭은 사람 확인 없이 Gmail 임시보관함까지 간다. 그런데 초안에는 이런 경고가 남는다.
- '확인 필요' 남음: 재안내 법령의 "1. 대상 제품: 확인 필요" · "2. 조건: 확인 필요",
  담당자용 요약의 "관련화주: 확인 필요", 팁 근거 줄의 "(조항 확인 필요)"
- 원문에 없는 숫자: 지난주 법령을 재안내하면 그 법령 원문이 이번 주 b1 결과에 없어서 생기는 경고

그래서 메일 초안을 만든 뒤 아래를 한다. 담당자가 고친 본문(final_body)이 있는 초안,
보낸 초안, 대상에서 빠진 초안은 건드리지 않는다. AI가 고친 본문은 ai_body에만 쓴다 (AGENTS.md 0-5).

1. 팁의 "근거: … 확인 필요" 줄: 같은 팁에 링크 있는 "출처:" 줄이 있으면 그 줄만 남기고 지운다.
2. "대상 제품·조건: 확인 필요" 줄: 그 법령 덩어리(제목·요약 원문)를 AI(core/llm.py)에 주고
   원문에 있는 말로만 채우게 한다. 원문에 없는 숫자가 들어가거나 못 채우면 그 줄을 지운다
   (지어낸 내용보다 빠진 줄이 낫다, AGENTS.md 0-6).
3. "관련화주: 확인 필요" (담당자용만): 법령 덩어리 + 고객사 가명 ID·키워드를 주고 관련 고객사를
   AI가 고른다. 이름은 이 PC에서 가명 ID → 이름으로 바꿔 넣는다 (AI에게 이름은 가지 않는다).
4. 원문에 없는 숫자 검사: 이번 주 b1 결과 + 저장한 재안내 글(법령 원문에서 코드가 만든 글)과
   담당자가 저장한 팁을 원문으로 보고 다시 검사한다.

AI가 꺼져 있거나 실패하면 2·3은 하지 않고 경고를 그대로 둔다.
"""

import json
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.core import llm, masking
from app.core.config import REPO_ROOT

PROMPT_VERSION = "auto_polish.v1"
PROMPT = REPO_ROOT / "backend" / "prompts" / "core" / f"{PROMPT_VERSION}.md"
CHECK = "확인 필요"
WHO = "관련화주"
NONE_WORD = "없음"
NUM = re.compile(r"\d+(?:[.,]\d+)?")
URL = re.compile(r"https?://\S+")
LAW_HEAD = re.compile(r"^\s*#\s*\[?「")
CONTEXT_BEFORE = 10
CONTEXT_AFTER = 4


class _AiLine(BaseModel):
    n: int
    text: str | None = None  # 바꾼 줄 (못 채우면 null → 줄을 지운다)
    customers: list[str] = Field(default_factory=list)  # 관련화주 줄: 고객사 가명 ID


class _AiOut(BaseModel):
    lines: list[_AiLine] = Field(default_factory=list)


class PolishResult(BaseModel):
    drafts: int = 0  # 다시 검사한 초안 수
    filled: int = 0  # AI가 채운 줄
    removed: int = 0  # 지운 줄 (근거 줄·못 채운 줄)
    left: int = 0  # 그래도 경고가 남은 초안
    message: str = ""


def _target(line: str) -> bool:
    from app.b2_mail.report.section1_unfit import LINK_MISSING

    return CHECK in line and "출처: 확인 필요" not in line and LINK_MISSING not in line


def _is_row(line: str) -> bool:
    """표 한 줄 (| 칸 | 칸 |)."""
    s = line.strip()
    return s.startswith("|") and s.endswith("|")


def _same_row_shape(old: str, new: str) -> bool:
    """AI가 고친 줄이 원래 표 줄과 칸 수가 같은 표 줄인지."""
    return _is_row(new) and new.strip().count("|") == old.strip().count("|")


def _has_source_link(lines: list[str]) -> bool:
    return any(ln.strip().startswith("출처:") and URL.search(ln) for ln in lines)


def _context(lines: list[str], i: int) -> str:
    """그 줄이 속한 법령 덩어리: 위쪽 가장 가까운 '# [「법령명」' 줄부터 아래 몇 줄."""
    start = max(0, i - CONTEXT_BEFORE)
    for j in range(i, start - 1, -1):
        if LAW_HEAD.match(lines[j]):
            start = j
            break
    return "\n".join(lines[start : i + CONTEXT_AFTER + 1])


def _numbers_ok(text: str, source: str) -> bool:
    return all(n in source for n in NUM.findall(URL.sub(" ", text)) if len(n) >= 2)


def _ask(user: str) -> _AiOut:
    system = PROMPT.read_text(encoding="utf-8")
    for _ in range(2):  # 형식이 틀리면 1번만 다시 (AGENTS.md 7장 2)
        try:
            return _AiOut.model_validate(llm.call_json(system, user, PROMPT_VERSION))
        except ValidationError:
            continue
    raise llm.AiError("AI 결과 형식 오류")


def _profiles() -> list[dict[str, Any]]:
    from app.b1_select.match.customers import load_customers
    from app.core.auto_report.ai_review import _profiles as profiles

    return profiles([c.customer_id for c in load_customers()])


def fix_body(
    body: str, source: str, names: dict[str, str], staff: bool, use_ai: bool
) -> tuple[str, int, int]:
    """(고친 본문, AI가 채운 줄 수, 지운 줄 수). 고칠 게 없으면 본문 그대로."""
    lines = body.splitlines()
    drop: set[int] = set()
    # 1) 팁 근거 줄: 출처 링크가 있으면 근거 줄은 뺀다
    if _has_source_link(lines):
        drop |= {i for i, ln in enumerate(lines) if ln.strip().startswith("근거:") and _target(ln)}
    asks = [i for i, ln in enumerate(lines) if _target(ln) and i not in drop]
    asks = [i for i in asks if staff or WHO not in lines[i]]
    filled = 0
    if asks and use_ai:
        items = [
            {
                "n": i,
                "line": lines[i].strip(),
                "who": WHO in lines[i],
                "context": _context(lines, i),
            }
            for i in asks
        ]
        data: dict[str, Any] = {"lines": items}
        if staff and any(x["who"] for x in items):
            data["customers"] = _profiles()
        user = masking.mask(json.dumps(data, ensure_ascii=False), names)
        try:
            out = _ask(user)
        except llm.AiError:
            out = None
        if out is not None:
            said = {x.n: x for x in out.lines}
            for i in asks:
                got = said.get(i)
                pad = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
                if WHO in lines[i]:
                    if got is None:
                        continue  # 답이 없으면 그대로 (경고로 남는다)
                    picked = [names[c] for c in got.customers if c in names]
                    lines[i] = f"{pad}{WHO}: {', '.join(picked) if picked else NONE_WORD}"
                    filled += 1
                    continue
                text = masking.unmask((got.text or "").strip(), names) if got else ""
                ctx = _context(lines, i)
                row = _is_row(lines[i])
                # 한 줄 자리에는 한 줄만 (12/12 KHW: 표 칸 하나를 채우라 했더니 제목+표를 통째로
                # 끼워 넣어 표가 두 번 보였음). 표 줄은 칸 수가 같은 표 줄로만 바꾼다.
                fits = "\n" not in text and (not row or _same_row_shape(lines[i], text))
                if text and fits and CHECK not in text and _numbers_ok(text, source + "\n" + ctx):
                    lines[i] = f"{pad}{text}"
                    filled += 1
                elif got is not None and not row:
                    drop.add(
                        i
                    )  # 원문으로 못 채움 → 줄을 지운다 (표 줄은 지우면 표가 깨져 그대로 둔다)
    new = "\n".join(ln for i, ln in enumerate(lines) if i not in drop)
    if body.endswith("\n"):
        new += "\n"
    return new, filled, len(drop)


def _recheck(body: str, ws: Any, others: list[str], source: str, run_id: int) -> list[str]:
    from app.b2_mail.draft import checks

    found = checks.check(body, ws, others, checks.saved_texts(run_id))
    out: list[str] = []
    for w in found:
        if w.startswith(checks.UNKNOWN_NUMBER):
            unknown = sorted(
                {n for n in NUM.findall(URL.sub(" ", body)) if len(n) >= 2 and n not in source}
            )
            if unknown:
                out.append(f"{checks.UNKNOWN_NUMBER}: " + ", ".join(unknown[:5]))
            continue
        out.append(w)
    return out


def polish(run_id: int, token: str | None, source_mode: str = "api") -> PolishResult:
    from app.b2_mail.draft import checks
    from app.b2_mail.draft.customer import is_dropped
    from app.b2_mail.input import load_customer_names, load_selection
    from app.core.config import get_settings
    from app.core.schema import MailKind, MailStatus
    from app.core.storage import repo

    ws = load_selection(run_id, token, source_mode)
    names = load_customer_names(token, source_mode)
    saved = repo.get_report(run_id) or {}
    source = "\n".join(
        [checks.corpus(ws), str(saved.get("reannounce") or ""), str(saved.get("tip") or "")]
    )
    use_ai = get_settings().llm_enabled
    res = PolishResult()
    for d in repo.list_drafts(run_id):
        if d.status == MailStatus.sent or is_dropped(d) or d.final_body is not None:
            continue
        staff = d.kind == MailKind.staff_summary
        body, filled, removed = fix_body(d.ai_body, source, names, staff, use_ai)
        others = [n for k, n in names.items() if k != d.customer_id] if d.customer_id else []
        warnings = _recheck(body, ws, others, source, d.run_id) + checks.other_warnings(d.warnings)
        if body != d.ai_body or warnings != d.warnings:
            if body != d.ai_body and d.status == MailStatus.approved:
                repo.revoke_approval(d.id)  # 본문이 바뀌면 승인을 푼다 (RULES.md 8-5)
            repo.update_draft(d.id, ai_body=body, warnings=warnings)
        res.drafts += 1
        res.filled += filled
        res.removed += removed
        res.left += 1 if warnings else 0
    parts = [f"AI가 채운 줄 {res.filled}", f"지운 줄 {res.removed}"]
    parts.append(f"경고 남은 메일 {res.left}통" if res.left else "경고 없음")
    if not use_ai:
        parts.append("AI가 꺼져 있어 '확인 필요' 줄은 채우지 못함")
    res.message = " · ".join(parts)
    # 이 메일을 만든 자료의 지문을 남긴다 → 자료가 바뀌면 화면이 "다시 만들기"를 띄운다 (12/11)
    from app.core.auto_report import freshness

    freshness.remember(run_id, ws)
    return res
