"""섹션 2 법령 개정 요약 (DESIGN.md 10-1, RULES.md 11-3).

- 새 개정이 있으면 소개 문장("주간 검역 관련 법령의 개정 소식을 안내 드립니다.", 과거 메일) 뒤에
  항목마다 "# 「법령·고시명」 구분 (번호 · 공포·고시일 · 시행일)" 제목 줄, 주요 내용(개정 요지),
  관련 식품유형. 원문 링크는 따로 "출처:" 줄을 두지 않고 # 제목 글자에 건다(12/8 미팅).
  조문 원문(주요 개정 조항)은 메일에 넣지 않는다(과거 메일에 없음, 12/5 대조).
- 법령명·번호·날짜·조항은 입력(b1, 원문) 값만 쓰고, 빈 칸은 "확인 필요".
- 개정 요지는 담당자 수정본(final_summary)이 있으면 그것을, 없으면 AI 요약을 쓴다.
- b1이 "새로 시행된 개정, 이미 보고한 것 제외"로 거른 목록은 본문에 모두 넣는다(누락 방지).
  사람이 봐야 하는 건 빼지 않고 담당자 확인용(check_lines, 보고서 맨 끝)에 함께 적는다.
- 새 개정이 없는 주: 담당자가 재안내 글을 저장했으면 그 글을 넣고, 없으면 섹션을 뺀다.
- 게시판 법령 소식: 선별에서 '법령 개정'(관련·검토 필요)으로 분류됐지만 법령 개정 목록에
  같은 법령명이 없는 글은 빠지지 않게 화면 전용 확인 목록에 보여 준다(메일 글에는 넣지 않음).
- 문구는 config/b2/report.json의 "section2"에만 둔다.
"""

import re
from datetime import date
from typing import Any

from pydantic import BaseModel

from app.b2_mail.report.section1_unfit import linked, unlink
from app.core.schema import Crosscheck, Label, LawChange, SelectedItem

LAW_NAME = re.compile(r"「([^」]+)」")
LABEL_KO = {Label.relevant: "관련", Label.review_needed: "검토 필요", Label.irrelevant: "무관"}

MISSING = "확인 필요"
MISMATCH = {Crosscheck.api_only, Crosscheck.notice_only}


def _v(x: object) -> str:
    return str(x) if x not in (None, "") else MISSING


ISO_DAY = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def day(x: object) -> str:
    """메일에 쓰는 날짜: 2026-11-27 → "2026.11.27." (최신 과거 메일 9번 모양, 12/5 대조).

    날짜 모양이 아니면 그대로, 없으면 "확인 필요". 화면 전용 확인 목록은 그대로 둔다.
    """
    v = _v(x)
    m = ISO_DAY.match(v)
    return f"{m.group(1)}.{m.group(2)}.{m.group(3)}." if m else v


def same_day(text: str) -> str:
    """글 속 "2026-11-27"을 모두 "2026.11.27."로 (비교용, 화면 ReannouncePanel의 sameDay와 같게)."""
    return re.sub(r"(\d{4})-(\d{2})-(\d{2})", r"\1.\2.\3.", text)


def head_key(line: str) -> str:
    """법령 글 첫 줄 비교용: 링크를 벗기고 날짜 모양을 맞춘다 (화면 ReannouncePanel의 headKey).

    12/8 미팅 뒤 제목에 원문 링크가 붙었다. 그 전에 저장한 글(링크 없음)과도 같은 법령으로 본다.
    """
    return same_day(unlink(line.strip()))


def head_name(line: str) -> str:
    """법령 글 첫 줄의 법령명(첫 「」 안, 띄어쓰기 뺌). 재안내 확인 목록 비교용 (#166, 12/11).

    b1(law/announced.mail_laws)은 재안내 글의 법령을 글에 적힌 법령명으로 돌려주고, 못 찾은 법령은
    날짜 없이 준다. 그래서 제목 줄 전체(날짜 포함)가 아니라 법령명으로 같은 법령인지 본다.
    """
    m = LAW_NAME.search(unlink(line.strip()))
    return "".join(m.group(1).split()) if m else head_key(line)


def _text() -> dict[str, Any]:
    from app.b2_mail.report.service import config  # service가 이 모듈을 import하므로 늦게 부른다

    data: dict[str, Any] = config()["section2"]
    return data


def summary_of(c: LawChange) -> str | None:
    return c.final_summary or c.ai_summary


def _field(label: str, value: object) -> str:
    """'   이름: 값' 한 칸. 값이 여러 줄이면 이름 아래에 한 단 더 들여 줄마다 쓴다.

    담당자가 [확인]한 AI 요지("- …\\n- …")나 조문 원문은 여러 줄이라, 그대로 이으면 둘째 줄부터
    맨 앞에 붙어 메일 모양이 깨진다(12/3 #91 연동 확인). 빈 줄은 뺀다.
    """
    rows = [r.strip() for r in _v(value).splitlines() if r.strip()]
    if len(rows) <= 1:
        return f"   {label}: {rows[0] if rows else MISSING}"
    return "\n".join([f"   {label}:", *(f"     {r}" for r in rows)])


def line(c: LawChange) -> str:
    """새 개정 한 건 (과거 메일 모양: "# 「고시명」 …" 제목 줄 → 내용). 조문 원문은 넣지 않는다."""
    foods = ", ".join(c.related_food_types) or MISSING
    return "\n".join(
        [
            "   # "
            + linked(
                f"「{_v(c.law_name)}」 {_v(c.change_type)} ({_v(c.number)} · "
                f"공포·고시 {day(c.promulgated_at)} · 시행 {day(c.effective_at)})",
                c.source_url,
            ),
            _field("주요 내용", summary_of(c)),
            f"   관련 식품유형: {foods}",
        ]
    )


def _short(c: LawChange) -> str:
    return (
        f"   - 「{_v(c.law_name)}」 ({_v(c.number)}) · "
        f"공포·고시 {_v(c.promulgated_at)} · 시행 {_v(c.effective_at)}"
    )


def _out_of_window(c: LawChange, period: tuple[date, date]) -> bool:
    """이번 주 새 법령이 아니면 True. b1 result.in_period와 같은 규칙 (12/10, #127 뒤):
    공포·고시일 기준, 공포일이 없으면 시행일, 둘 다 없으면 기간 안으로 본다."""
    d = c.promulgated_at or c.effective_at
    if d is None:
        return False
    start, end = period
    return not (start <= d <= end)


def _new_day(c: LawChange) -> date | None:
    return c.promulgated_at or c.effective_at


def order_new(changes: list[LawChange]) -> list[LawChange]:
    """메일 법령 순서 ① 최근 공지 먼저 (12/8 미팅): 공포·고시일(없으면 시행일)이 늦은 것부터.
    날짜가 둘 다 없으면 맨 뒤. 같은 날은 b1이 준 순서 그대로."""
    dated = [(d, c) for c in changes if (d := _new_day(c)) is not None]
    dated.sort(key=lambda p: p[0], reverse=True)
    return [c for _, c in dated] + [c for c in changes if _new_day(c) is None]


def _as_date(v: str | None) -> date | None:
    """'2026-12-01'·'2026.12.01.' 같은 b1 날짜 글 → date. 못 읽으면 None."""
    m = re.search(r"(\d{4})\D(\d{1,2})\D(\d{1,2})", v or "")
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
    except ValueError:
        return None


def order_options(opts: list["ReannounceOption"], today: date) -> list["ReannounceOption"]:
    """재안내 고르기 순서 ② 곧 시행 먼저 (12/8 미팅): 아직 시행 전인 것은 시행일이 가까운 순,
    그다음 이미 시행된 것은 최근 시행 순, 시행일을 모르는 것은 맨 뒤."""
    dated = [(d, o) for o in opts if (d := _as_date(o.effective_at)) is not None]
    soon = sorted((p for p in dated if p[0] >= today), key=lambda p: p[0])
    past = sorted((p for p in dated if p[0] < today), key=lambda p: p[0], reverse=True)
    unknown = [o for o in opts if _as_date(o.effective_at) is None]
    return [o for _, o in soon + past] + unknown


def _group(title: str, lines: list[str]) -> list[str]:
    return [f"  ■ {title} ({len(lines)}건)", *lines] if lines else []


def _norm(name: str) -> str:
    return re.sub(r"\s+", "", name)


def board_only(changes: list[LawChange], board: list[SelectedItem]) -> list[SelectedItem]:
    """게시판 법령 소식 중 법령 개정 목록에 같은 법령명(「…」)이 없는 글. 이름이 없으면 남긴다."""
    known = {_norm(c.law_name) for c in changes if c.law_name}
    out = []
    for i in board:
        m = LAW_NAME.search(i.raw.title or "")
        if not (m and _norm(m.group(1)) in known):
            out.append(i)
    return out


def _board_line(item: SelectedItem, names: dict[str, str]) -> str:
    label = item.selection.final_label or item.selection.ai_label
    cands = [
        names.get(m.customer_id, m.customer_id)
        for m in item.matches
        if (m.final_matched if m.final_matched is not None else m.ai_matched)
    ]
    return (
        f"   - [{_v(item.raw.posted_at)}] {item.raw.title or MISSING}"
        f" / 선별: {LABEL_KO.get(label, label)} / 관련 고객사 후보: {', '.join(cands) or '없음'}"
        f"\n     출처: {_v(item.raw.url)}"
    )


def check_lines(
    changes: list[LawChange],
    period: tuple[date, date],
    reannounce: str | None,
    board: list[SelectedItem] | None = None,
    names: dict[str, str] | None = None,
    allowed_heads: set[str] | None = None,
) -> list[str]:
    """화면 전용 확인 목록: 게시판 법령 소식, 요약 미확인, 대조 불일치, 기간 밖, 재안내 안내.

    allowed_heads: 지금 재안내가 허용된 법령 글의 첫 줄들 (b1 #96). None이면(못 읽음) 보지 않는다.
    """
    t = _text()
    out: list[str] = []
    extra = board_only(changes, board or [])
    out += _group(t["check_board"], [_board_line(i, names or {}) for i in extra])
    out += _group(t["check_unconfirmed"], [_short(c) for c in changes if not c.final_summary])
    out += _group(t["check_mismatch"], [_short(c) for c in changes if c.crosscheck in MISMATCH])
    out += _group(t["check_missing"], missing_lines(changes, reannounce))
    out += _group(
        t["check_window"],
        [_short(c) for c in changes if _out_of_window(c, period)],
    )
    if reannounce and allowed_heads is not None:
        # 법령명으로 비교한다 (#166 뒤 b1은 못 찾은 법령을 날짜 없이 준다, 12/11 #166 리뷰).
        # 날짜 모양(#101 전 "2026-11-27")·링크 유무와 상관없이 같은 법령으로 본다.
        allowed = {head_name(a) for a in allowed_heads}
        stale = [unlink(h) for h in law_heads(reannounce) if head_name(h) not in allowed]
        out += _group(t["check_reannounce_stale"], [f"   - {h.lstrip('# ')}" for h in stale])
    if not changes and not reannounce:
        out.append(f"  ■ {t['check_reannounce_hint']}")
    return out


def _missing_labels(lines: list[str]) -> list[str]:
    """'확인 필요'가 든 줄의 이름 (예: "1. 대상 제품: 확인 필요" → "대상 제품")."""
    out: list[str] = []
    for ln in lines:
        if MISSING not in ln or _LAW_HEAD.match(ln.strip()):
            continue
        label = re.sub(r"^\s*(?:#|\d+[.)]|[-·■])?\s*", "", ln.split(":")[0]).strip()
        out.append(label if ":" in ln and label else ln.strip()[:30])
    return out


def missing_lines(changes: list[LawChange], reannounce: str | None) -> list[str]:
    """새 개정·재안내 글에서 '확인 필요'가 남은 법령마다 한 줄 (12/9 KHW: 메일에 그대로 나가서).

    제목 줄의 날짜·번호가 '확인 필요'면 그 법령도 넣는다.
    """
    out: list[str] = []
    for c in changes:
        body = line(c)
        if MISSING in body:
            labels = _missing_labels(body.splitlines()[1:])
            head = MISSING in body.splitlines()[0]
            what = " · ".join(([] if not head else ["제목 칸"]) + labels)
            out.append(f"{_short(c)} → {what}")
    if reannounce:
        title = ""
        block: list[str] = []
        blocks: list[tuple[str, list[str]]] = []
        for ln in reannounce.splitlines():
            if _LAW_HEAD.match(ln.strip()):
                if title or block:
                    blocks.append((title, block))
                title, block = unlink(ln.strip()).lstrip("# "), []
            else:
                block.append(ln)
        blocks.append((title, block))
        for title, rows in blocks:
            labels = _missing_labels(rows)
            if MISSING in title:
                labels = ["제목 칸", *labels]
            if labels:
                out.append(f"   - {title or '재안내 글'} → {' · '.join(labels)}")
    return out


# 재안내 고르기 글 첫 줄 "# 「법령명」 … (… · 공포·고시 … · 시행 …)"
# 12/8부터는 "# [「법령명」 …](링크)"처럼 제목에 링크가 붙는다. 둘 다 알아본다.
# (화면 ReannouncePanel의 isLawHead와 같은 모양)
_LAW_HEAD = re.compile(r"^#\s*\[?「[^」]+」.*공포·고시 .*시행 ")


def law_heads(text: str) -> list[str]:
    """재안내 글 안의 법령 글 첫 줄들."""
    return [ln.strip() for ln in text.splitlines() if _LAW_HEAD.match(ln.strip())]


_SOURCE_LINE = re.compile(r"^\s*출처\s*:\s*(?P<url>\S.*?)\s*$")
_HEAD_PARTS = re.compile(r"^(?P<lead>\s*#\s*)(?P<text>「.*)$")


def link_heads(text: str) -> str:
    """12/8 전에 저장한 재안내 글: 법령 덩어리의 "출처: 주소" 줄을 # 제목 링크로 옮긴다.

    12/8 미팅 뒤 고르기 글은 처음부터 "# [「법령명」 …](주소)" 모양이지만, 그 전에 저장한 글은
    제목 아래 "출처:" 줄이 따로 있다. 메일에는 새 모양으로 나가게 한다.
    - 이미 링크가 걸린 제목, 법령 덩어리 밖의 "출처:" 줄(직접 쓴 글)은 그대로 둔다.
    - 출처 값이 주소가 아니면("확인 필요" 등) 제목 뒤에 "(출처 확인 필요)"를 붙이고 줄을 뺀다.
    """
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        m = _HEAD_PARTS.match(ln)
        if not (m and _LAW_HEAD.match(ln.strip())):
            out.append(ln)
            i += 1
            continue
        end = i + 1
        while end < len(lines) and not _LAW_HEAD.match(lines[end].strip()):
            end += 1
        block = lines[i + 1 : end]
        found = [(k, s) for k, b in enumerate(block) if (s := _SOURCE_LINE.match(b))]
        if not found:
            out += [ln, *block]
        else:
            k, s = found[0]
            url = s.group("url") if re.match(r"https?://\S+$", s.group("url")) else None
            out += [m.group("lead") + linked(m.group("text"), url), *block[:k], *block[k + 1 :]]
        i = end
    return "\n".join(out)


def _keep(law_id: str | None, customer_id: str, law_customers: dict[str, list[str]]) -> bool:
    """이 고객사 메일에 넣을 법령인지. b1 목록에 없는 법령(모르는 것)은 빠뜨리지 않게 넣는다."""
    if law_id is None or law_id not in law_customers:
        return True
    return customer_id in law_customers[law_id]


def for_customer(
    changes: list[LawChange],
    reannounce: str | None,
    customer_id: str,
    law_customers: dict[str, list[str]] | None,
    reannounce_ids: dict[str, str] | None = None,
) -> tuple[list[LawChange], str | None]:
    """고객사 메일의 법령 섹션: LSH 법령 카드에서 이 고객사를 고른 법령만 (b1 #115, 12/7).

    - law_customers가 None이면(샘플·정보 없음) 거르지 않는다 (예전처럼 모든 고객사에 넣음).
    - 새 개정: 법령 id로 거른다.
    - 재안내 글: "# 「법령명」 …" 첫 줄로 시작하는 덩어리마다 법령명 → id(reannounce_ids)로 거른다.
      법령 덩어리 앞의 직접 쓴 글과, id를 모르는 덩어리는 그대로 둔다 (누락 방지).
      법령 덩어리가 모두 빠지고 직접 쓴 글도 없으면 재안내 글은 없다.
    """
    if law_customers is None:
        return changes, reannounce
    kept = [c for c in changes if _keep(c.id, customer_id, law_customers)]
    if not reannounce:
        return kept, reannounce
    ids = reannounce_ids or {}
    head, blocks = _split_blocks(reannounce)
    out = list(head)
    for b in blocks:
        m = LAW_NAME.search(b[0])
        if _keep(ids.get(m.group(1)) if m else None, customer_id, law_customers):
            out += b
    if blocks and len(out) == len(head) and not "".join(head).strip():
        return kept, None
    text = "\n".join(out).strip("\n")
    return kept, text or None


class LawWho(BaseModel):
    """담당자용 요약의 법령마다 붙일 관련 화주 (SAMC 12/10: 부적합·법령·검사지시마다 관련 화주).

    고객사 메일에는 넘기지 않는다(다른 고객사 이름이 나가면 안 됨).
    """

    law_customers: dict[str, list[str]]  # 법령 id → 고객사 가명 ID (b1 /law/customers)
    names: dict[str, str]  # 고객사 가명 ID → 화면 이름
    reannounce_ids: dict[str, str] = {}  # 재안내 글의 법령명 → 법령 id


def who_line(law_id: str | None, who: LawWho) -> str:
    """'   관련화주: A사, B사'. 법령 카드에 없는 법령은 확인 필요, 고른 고객사가 없으면 없음."""
    t = _text()
    if law_id is None or law_id not in who.law_customers:
        value = t["law_customer_unknown"]
    else:
        ids = who.law_customers[law_id]
        value = ", ".join(who.names.get(i, i) for i in ids) if ids else t["law_no_customer"]
    return f"   {t['law_customers']}: {value}"


def _split_blocks(text: str) -> tuple[list[str], list[list[str]]]:
    """재안내 글 → (법령 덩어리 앞 글, ['# 「법령명」…' 첫 줄로 시작하는 덩어리들])."""
    head: list[str] = []
    blocks: list[list[str]] = []
    for ln in text.splitlines():
        if _LAW_HEAD.match(ln.strip()):
            blocks.append([ln])
        elif blocks:
            blocks[-1].append(ln)
        else:
            head.append(ln)
    return head, blocks


def _with_who(reannounce: str, who: LawWho) -> str:
    """재안내 글의 법령 덩어리마다 끝에 관련화주 줄을 붙인다 (덩어리 끝 빈 줄 앞)."""
    head, blocks = _split_blocks(reannounce)
    out = list(head)
    for b in blocks:
        m = LAW_NAME.search(unlink(b[0]))
        law_id = who.reannounce_ids.get(m.group(1)) if m else None
        n = len(b)
        while n > 1 and not b[n - 1].strip():
            n -= 1
        out += [*b[:n], who_line(law_id, who).strip(), *b[n:]]
    return "\n".join(out)


def render(
    changes: list[LawChange], reannounce: str | None = None, who: LawWho | None = None
) -> str:
    """본문만 만든다 (담당자용·고객사 메일 공통). 확인용 목록은 check_lines().

    - 새 개정이 있으면 개정 목록을 먼저 쓰고, 재안내 글이 있으면 그 아래에 후순위로 붙인다.
    - 새 개정이 없으면 재안내 글만 (안내 문장과 함께, intro()).
    - 둘 다 없으면 빈 글("") — 섹션을 통째로 뺀다(과거 메일 9번).
    - who: 담당자용 요약에서만 법령마다 '관련화주' 줄을 붙인다 (SAMC 12/10).
    """
    t = _text()
    reannounce = link_heads(reannounce) if reannounce else reannounce
    if reannounce and who is not None:
        reannounce = _with_who(reannounce, who)
    again = [f"   {ln}" for ln in reannounce.splitlines()] if reannounce else []
    if changes:
        lines = [line(c) + (f"\n{who_line(c.id, who)}" if who else "") for c in changes]
        body = [f"   {t['law_intro']}", "", "\n\n".join(lines)]
        if again:
            body += ["", f"   ■ {t['reannounce_extra_title']}", *again]
    elif again:
        body = [f"   {intro(reannounce or '')}", *again]
    else:
        return ""
    return "\n".join(body)


class ReannounceOption(BaseModel):
    """재안내 칸 고르기 목록 한 줄 (b1 #96 칸 값으로 b2 양식 글을 만든 것)."""

    law_id: str
    title: str  # 고르기 목록 이름 (b1이 준 그대로)
    text: str  # 재안내 칸에 넣을 글 (조문 원문은 넣지 않는다)
    articles: str | None  # 조문 원문: 화면 [원문 보기] 전용, 메일에 넣지 않는다
    ai_used: bool  # 담당자가 확인한 요지가 없어 AI 발췌를 썼다 → 화면에 "확인 필요" 경고
    source_url: str | None
    # 고르기 목록에 붙이는 날짜 (12/10, 미팅 12/8 "법령마다 공포·고시일, 시행일 표시")
    promulgated_at: str | None = None
    effective_at: str | None = None
    # b1 재안내 후보가 붙여 주는 정보 (#165, 12/11): 화면 고르기 목록 표시용, 메일에는 넣지 않는다
    when: str | None = None  # "곧 시행" · "이미 시행" · "시행일 확인 필요"
    last_announced: str | None = None  # 마지막으로 안내한 주차
    how: str | None = None  # "새 법령" · "재안내" · "과거 메일"


def _s(raw: dict[str, Any], key: str) -> str | None:
    v = raw.get(key)
    return str(v).strip() if v not in (None, "") and str(v).strip() else None


def _bullets(text: str) -> list[str]:
    """b1 고객사 지침 글 → 줄 목록.
    줄바꿈이나 "… . - …"처럼 한 줄에 이어 붙은 "- " 항목을 나눈다."""
    parts: list[str] = []
    for line in text.splitlines():
        parts += re.split(r"(?<=[.。])\s+-\s+", line.strip())
    return [p.strip().removeprefix("- ").strip() for p in parts if p.strip(" -")]


def _target_lines(form: list[str], raw: dict[str, Any]) -> list[str]:
    """1. 대상 제품 / 2. 조건 및 방법 줄 (12/10 KHW, 이름은 12/12 정답지 메일처럼).
    b1이 준 값(담당자 수정본 → AI 초안)을 쓰고, 없으면 "확인 필요".
    조건이 여러 개면 "2. 조건 및 방법:" 아래에 "- " 줄로 나눈다."""
    products_label, conditions_label = form[0], form[1]
    products = _s(raw, "target_products") or MISSING
    out = [f"{products_label}: {products}"]
    items = _bullets(_s(raw, "conditions") or "")
    if not items:
        out.append(f"{conditions_label}: {MISSING}")
    elif len(items) == 1:
        out.append(f"{conditions_label}: {items[0]}")
    else:
        out += [f"{conditions_label}:", *(f"  - {i}" for i in items)]
    return out


def reannounce_option(raw: dict[str, Any]) -> ReannounceOption:
    """b1 재안내 항목 → 과거 메일(4·6·8·10번) 모양의 글.

    # [「법령명」 구분 (번호 · 공포·고시 날짜 · 시행 날짜)](링크)  ← 제목에 원문 링크 (12/8)
    1. 대상 제품: 위스키      ← b1 target_products (담당자 수정본 → AI 초안), 없으면 확인 필요
    2. 조건 및 방법: …       ← b1 conditions, 여러 개면 "  - " 줄로 (12/10)
    # 요약 : 확인한 요지 (없으면 AI 발췌)

    첫 안내 문장("이번주는 … 재안내드립니다.")은 render()가 붙이므로 여기서 쓰지 않는다.
    # 요약 줄은 과거 메일 10번처럼 노란 형광펜(==…==)으로 둔다. 담당자가 형광펜 버튼으로 끌 수 있다.
    조문 원문(articles)은 공포문까지 든 긴 글이라 메일에 넣지 않는다
    (과거 메일에 원문 없음, 12/4 KHW).
    """
    t = _text()
    kind = f" {_s(raw, 'change_type')}" if _s(raw, "change_type") else ""
    summary = _s(raw, "summary")
    ai = _s(raw, "ai_summary")
    body = summary or ai
    rows = [r.strip() for r in (body or MISSING).splitlines() if r.strip()]
    head = t["reannounce_summary"]
    lines = [
        "# "
        + linked(
            f"「{_v(_s(raw, 'law_name'))}」{kind} ({_v(_s(raw, 'number'))} · "
            f"공포·고시 {day(_s(raw, 'promulgated_at'))} · 시행 {day(_s(raw, 'effective_at'))})",
            _s(raw, "source_url"),
        ),
        *_target_lines(t["reannounce_form"], raw),
        f"=={head} : {rows[0]}==" if len(rows) == 1 else f"=={head} :==",
        *(f"  =={r}==" for r in (rows if len(rows) > 1 else [])),
    ]
    return ReannounceOption(
        law_id=str(raw.get("law_id", "")),
        title=_s(raw, "title") or _v(_s(raw, "law_name")),
        text="\n".join(lines),
        articles=_s(raw, "articles"),
        ai_used=summary is None and ai is not None,
        source_url=_s(raw, "source_url"),
        promulgated_at=_s(raw, "promulgated_at"),
        effective_at=_s(raw, "effective_at"),
    )


def intro(reannounce: str) -> str:
    """새 개정이 없는 주의 재안내 첫 문장 (과거 메일 문장 그대로, #98 리뷰).

    - 고르기로 넣은 법령 글이 있으면 10번:
      "…이전에 안내드린 「A」, 「B」의 개정사항에 대하여 재안내드립니다."
    - 직접 쓴 글뿐이면 4번:
      "이번 주는 관련 법령의 개정이 없어, 이전에 안내드린 중요한 내용을 재안내드립니다."
    """
    t = _text()
    names: list[str] = []
    for h in law_heads(reannounce):
        m = LAW_NAME.search(h)
        if m and f"「{m.group(1)}」" not in names:
            names.append(f"「{m.group(1)}」")
    if not names:
        return str(t["reannounce_intro"])
    return str(t["reannounce_intro_named"]).format(names=", ".join(names))
