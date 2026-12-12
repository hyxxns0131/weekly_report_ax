"""B2-07 팁 초안. 모양은 실제 예시 메일(11월 4주차) 섹션 3을 따른다.

    제목
    1) 문장  2) 문장 …
    # 참고
    끝맺음
    근거:/출처: 줄 + 링크   ← 설정·원문 값을 코드가 붙인다 (AI가 쓰지 않음)

- AI(core/llm.call_json)는 제목·문장·참고·끝맺음만 JSON으로 쓴다. Pydantic으로 검증하고
  형식이 틀리면 1번만 다시 부른다. 또 틀리거나 AI가 꺼져 있으면 규칙 초안(빈 틀)으로 돌아간다.
- AI 글에 입력 자료에 없던 숫자·날짜가 있으면 그 줄에 "(확인 필요)"를 붙이고 경고를 남긴다.
- 초안은 저장하지 않는다. 담당자가 다듬어 [섹션 3에 넣기]로 저장한 글만 보고서에 들어간다.
"""

import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.b2_mail.tips.topics import Topic, config
from app.core import llm
from app.core.config import REPO_ROOT, get_settings

PROMPTS = REPO_ROOT / "backend" / "prompts" / "b2"
NUMBER = re.compile(r"\d+(?:[.,:/~-]\d+)*")
LEAD = re.compile(r"^\s*(?:\d+[).]|[-#•*·])\s*")
CHECK = "(확인 필요)"
# 원문에 두 자리 연도로 쓴 날짜 ('17. 5. 23. · 26. 12. 11.)
# AI는 2017년·2026년으로 풀어 쓴다
SHORT_YEAR = re.compile(r"[’'‘](\d{2})(?!\d)|(?<!\d)(\d{2})\.\s*\d{1,2}\.\s*\d{1,2}(?!\d)")
# 날짜 모양(2026.12.11 · 2026-12-11 · 2026/12/11)만 낱개로 쪼갠다. 2.2mg 같은 검출값은 쪼개지 않는다
DATE = re.compile(r"\d{4}[./-]\d{1,2}[./-]\d{1,2}")
PARTS = re.compile(r"[./-]")
# 연도 없이 쓴 날짜(12.11 · 12/11(목)).
# 뒤에 단위가 오면(2.2 mg) 날짜가 아니라 검출값이라 쪼개지 않는다
MONTH_DAY = re.compile(
    r"(?<![\d.])(1[0-2]|0?[1-9])[./](3[01]|[12]\d|0?[1-9])"
    r"(?![\d.]?\d)(?!\s*[a-zA-Zμ%℃㎎㎏])"
)


class AiTip(BaseModel):
    """AI가 돌려주는 JSON (prompts/b2/tips.v2.md, v1과 같은 모양)."""

    title: str = Field(min_length=1, max_length=120)
    points: list[str] = Field(min_length=1)
    notes: list[str] = Field(default_factory=list)
    closing: str = ""

    @field_validator("points", "notes")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        return [s for s in (LEAD.sub("", x).strip() for x in v) if s]


class TipDraft(BaseModel):
    topic_id: str
    text: str
    by_ai: bool  # True면 화면에 "AI 결과 · 담당자 확인 전"
    prompt_version: str | None = None
    warnings: list[str] = Field(default_factory=list)


def compose(title: str, points: list[str], notes: list[str], closing: str, basis: list[str]) -> str:
    lines = [title.strip()]
    lines += [f"{n}) {p}" for n, p in enumerate(points, start=1)]
    lines += [f"# {x}" for x in notes]
    if closing.strip():
        lines.append(closing.strip())
    return "\n".join([*lines, *basis])


def rule_draft(topic: Topic, warnings: list[str] | None = None) -> TipDraft:
    """AI 없이 만드는 초안. 문장 자리에 빈 칸('(담당자 작성 …')을 둔다.

    '이번 주 자료에서' 주제는 12/10 KHW 결정으로 지웠다 → 주제는 모두 고정(추가 포함) 주제다.
    """
    t = config()["texts"]
    points, closing = [t["point_placeholder"]], t["closing_fixed"]
    text = compose(topic.title, points, [], closing, topic.basis)
    return TipDraft(topic_id=topic.id, text=text, by_ai=False, warnings=warnings or [])


def _prompt(version: str) -> str:
    return (PROMPTS / f"{version}.md").read_text(encoding="utf-8")


def _user(topic: Topic, cfg: dict[str, Any]) -> str:
    facts = "\n".join(f"- {f}" for f in topic.facts) or "- (이번 주 자료 없음)"
    return (
        f"주제: {topic.title}\n안내할 내용: {topic.guide}\n"
        f"문장 수: {cfg['max_points']}개 이하, 참고: {cfg['max_notes']}개 이하\n"
        f"이번 주 원문 사실:\n{facts}"
    )


def known_numbers(source: str) -> set[str]:
    """원문에 있는 숫자. 같은 값을 다르게 쓴 것도 원문에 있는 것으로 본다 (12/12 KHW).

    - '2026.12.11'처럼 이어 쓴 날짜는 2026·12·11 낱개로도 (AI가 2026년 12월 11일로 풀어 쓴다).
      날짜 모양만 쪼갠다: 2.2mg 같은 검출값을 쪼개면 틀린 숫자를 못 잡는다
    - '17. 5. 23.·'26.12.11처럼 두 자리로 쓴 연도는 2017·2026으로도
    - 12.11처럼 연도 없이 쓴 날짜는 12·11 낱개로도 (AI가 12월 11일로 풀어 쓴다, #181 리뷰)
    """
    known: set[str] = set()
    known.update(NUMBER.findall(source))
    for d in DATE.findall(source):
        known.update(p for p in PARTS.split(d) if p)
    for m in SHORT_YEAR.finditer(source):
        known.add(f"20{m.group(1) or m.group(2)}")
    for m in MONTH_DAY.finditer(source):
        known.update(m.groups())
    return known


def _flag_numbers(text: str, source: str, warn: str) -> tuple[str, list[str]]:
    """원문(source)에 없는 숫자가 있는 줄에 (확인 필요)를 붙인다."""
    known = known_numbers(source)
    warnings: list[str] = []
    out: list[str] = []
    for line in text.splitlines():
        bad = [n for n in NUMBER.findall(line) if n not in known]
        if bad:
            warnings += [warn.format(value=n) for n in bad]
            line = f"{line} {CHECK}"
        out.append(line)
    return "\n".join(out), warnings


def ai_draft(topic: Topic) -> TipDraft:
    cfg = config()
    t = cfg["texts"]
    if not get_settings().llm_enabled:
        return rule_draft(topic, [t["warn_ai_off"]])
    version = cfg["prompt"]
    system, user = _prompt(version), _user(topic, cfg)
    tip: AiTip | None = None
    try:
        for _ in range(2):  # 형식이 틀리면 1번만 다시 부른다 (AGENTS.md 7장 2)
            try:
                tip = AiTip.model_validate(llm.call_json(system, user, version))
                break
            except ValidationError:
                continue
    except llm.AiError as e:
        return rule_draft(topic, [t["warn_ai_failed"].format(reason=e)])
    if tip is None:
        return rule_draft(topic, [t["warn_ai_failed"].format(reason=t["warn_ai_format"])])

    points = tip.points[: cfg["max_points"]]
    notes = tip.notes[: cfg["max_notes"]]
    body = compose(tip.title, points, notes, tip.closing, [])
    # 숫자 검사는 AI가 쓴 부분만. "1)" 같은 번호는 코드가 붙인 것이라 원문에 넣어 둔다.
    numbering = " ".join(str(n) for n in range(1, len(points) + 1))
    source = "\n".join([topic.title, topic.guide, *topic.facts, numbering])
    body, warnings = _flag_numbers(body, source, t["warn_number"])
    warnings.insert(0, t["warn_fixed_ai"])
    text = "\n".join([body, *topic.basis])
    return TipDraft(
        topic_id=topic.id, text=text, by_ai=True, prompt_version=version, warnings=warnings
    )


def has_placeholder(tip: str | None) -> bool:
    return bool(tip) and config()["placeholder"] in (tip or "")
