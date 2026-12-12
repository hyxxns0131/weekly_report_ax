"""부적합 섹션 + 통관단계 검사지시 섹션 (DESIGN.md 10-1, 과거 메일 10통 형식).

- 두 섹션은 따로 만든다(render_unfit, render_inspection). 과거 메일처럼 부적합은 늘 1번,
  검사지시는 별도 섹션이며 넣을 건이 없으면 섹션을 통째로 뺀다(빈 글).
- 본문: 고객사 관련 부적합 / 고객사 관련 통관단계 검사지시. 같은 제조사 건을 맨 위에 둔다.
  "관련 화주"에는 확정된 판단만 넣는다: 담당자가 b1에서 [유지]한 것(final_matched=True),
  또는 담당자 확인 전이라도 신뢰도 높음(같은 제조사·HS·원산지+식품유형).
  확인 전 + 신뢰도 중간(식품유형만 일치 등, RULES.md 11-2 "검토 필요")은 본문에 넣지 않는다.
- 화면 전용 확인 목록(check_lines): 고객사 판단 확인 전 후보, 고객사와 맞지 않은
  부적합·검사지시, 그 밖의 관련 소식, 검토 필요. 메일 글에는 들어가지 않는다.
- 숫자·날짜는 입력 값만 쓰고, 빈 칸은 "확인 필요". 판단 값은 final_*가 있으면 그것을 쓴다.
- 문구는 config/b2/report.json의 "section1"에만 둔다.
"""

import re
from datetime import date
from typing import Any

from app.core.schema import Category, Confidence, CustomerMatch, Label, MatchRule, SelectedItem

UNFIT = {Category.unfit}
INSPECTION = {Category.inspection_order}
MISSING = "확인 필요"


def label_of(item: SelectedItem) -> Label:
    return item.selection.final_label or item.selection.ai_label


def category_of(item: SelectedItem) -> Category:
    return item.selection.final_category or item.selection.ai_category


def _matched(m: CustomerMatch) -> bool:
    return m.final_matched if m.final_matched is not None else m.ai_matched


def matched_ids(item: SelectedItem) -> list[str]:
    """AI 또는 담당자 기준 '관련'인 고객사 (확인 전 후보 포함). 고객사 메일·검증이 쓴다."""
    return [m.customer_id for m in item.matches if _matched(m)]


def _confirmed(m: CustomerMatch) -> bool:
    """본문에 넣어도 되는 판단: 담당자 [유지], 또는 확인 전이라도 신뢰도 높음."""
    if m.final_matched is not None:
        return m.final_matched
    return m.ai_matched and m.confidence == Confidence.high


def confirmed_ids(item: SelectedItem) -> list[str]:
    return [m.customer_id for m in item.matches if _confirmed(m)]


def _pending(item: SelectedItem) -> list[CustomerMatch]:
    """담당자 확인 전 + 신뢰도 중간 후보. b1 고객사 판단 화면에서 [유지]/[제외]가 필요하다."""
    return [m for m in item.matches if _matched(m) and not _confirmed(m)]


def pick(items: list[SelectedItem]) -> list[SelectedItem]:
    """보고서 섹션 1: 선별이 '관련'인 부적합·검사지시·기타 관련 소식."""
    return [
        i for i in items if label_of(i) == Label.relevant and category_of(i) != Category.law_change
    ]


def mail_items(items: list[SelectedItem]) -> list[SelectedItem]:
    """메일 본문에 들어갈 수 있는 항목: 부적합·통관단계 검사지시만.

    '그 밖의 관련 소식'은 담당자용·고객사 메일 모두 본문에 넣지 않고 확인 목록에만 둔다
    (담당자가 요약 메일에서 못 본 내용이 고객사에게 나가지 않게).
    """
    return [i for i in items if category_of(i) in UNFIT | INSPECTION]


def pick_review(items: list[SelectedItem]) -> list[SelectedItem]:
    """담당자 확인용: 선별이 '검토 필요'인 항목 (법령 개정은 섹션 2에서 다룬다)."""
    return [
        i
        for i in items
        if label_of(i) == Label.review_needed and category_of(i) != Category.law_change
    ]


def same_maker(item: SelectedItem, customer_id: str | None = None) -> bool:
    """고객사 수입 이력과 제조사가 같은 건 (RULES.md 11-2 순서 1). 강조해서 맨 위에 둔다.

    customer_id를 주면 그 고객사의 판단만 본다 (고객사 메일용).
    """
    return any(
        _confirmed(m)
        and m.rule == MatchRule.maker
        and (customer_id is None or m.customer_id == customer_id)
        for m in item.matches
    )


def _v(x: object) -> str:
    return str(x) if x not in (None, "") else MISSING


def _text() -> dict[str, Any]:
    from app.b2_mail.report.service import config  # service가 이 모듈을 import하므로 늦게 부른다

    data: dict[str, Any] = config()["section1"]
    return data


_PRODUCT_CLASS = re.compile(r"제품구분\s*:\s*([^/\n]+)")


def product_class(item: SelectedItem) -> str | None:
    """원문의 '제품구분'(가공식품, 기구또는용기.포장 …)을 과거 메일 표기로. 없으면 None.

    과거 메일(8·10번)은 대괄호에 식품유형·재질이 아니라 제품구분을 쓴다:
    "[기구 또는 용기·포장] 에어프라이어", "[가공식품] 냉동흰다리새우살".
    """
    m = _PRODUCT_CLASS.search(item.raw.body or "")
    if not m:
        return None
    raw = m.group(1).strip()
    labels: dict[str, str] = _text().get("product_class_labels", {})
    return labels.get(raw) or raw.replace(".", "·")


def _product(item: SelectedItem) -> str:
    """항목 이름 자리: "[제품구분] 제품명" (원문에 제품구분이 없으면 "[식품유형] 제품명").

    과거 메일처럼 제품명은 한글만 쓴다 (한글이 없을 때만 영문).
    제품명이 없는 항목(검사지시 공지, 안내문 등)은 원문 제목을 쓴다.
    제품명도 제목도 없을 때만 "확인 필요".
    """
    e = item.extracted
    title = item.raw.title or MISSING
    if e is None:
        return title
    name = e.product_name_ko or e.product_name_en or ""
    food = product_class(item) or e.food_type_std or e.food_type_raw
    if not name:
        return f"[{food}] {title}" if food else title  # 공지·안내문: 제목으로 무슨 건인지 보여 준다
    return f"[{_v(food)}] {name}"


def _customers(item: SelectedItem, names: dict[str, str]) -> str:
    """관련 화주: 고객사 이름만 (실제 메일 형식). 판단 근거는 b1 고객사 판단 화면에서 본다.

    같은 제조사로 걸린 고객사에는 강조 표시를 붙인다.
    """
    found = [m for m in item.matches if _confirmed(m)]
    if not found:
        return "없음"
    mark = _text()["same_maker_mark"]
    return ", ".join(
        names.get(m.customer_id, m.customer_id) + (f" {mark}" if m.rule == MatchRule.maker else "")
        for m in found
    )


def _customers_cell(item: SelectedItem, names: dict[str, str]) -> str:
    """표의 관련 화주 칸: 화주마다 한 줄씩 굵게 (12/11 담당자 메일 = 정답지, 12/12 KHW).

    " // "는 칸 안 줄바꿈(send/mail_html.CELL_BR). 확정된 화주가 없으면 "없음".
    """
    text = _customers(item, names)
    if text == "없음":
        return text
    return " // ".join(f"**{_cell(n)}**" for n in text.split(", "))


def _cell(x: object) -> str:
    """표 칸 하나: 줄바꿈·'|'를 지워 표가 깨지지 않게 한다. 빈 칸은 "확인 필요"."""
    return " ".join(_v(x).replace("|", "/").split())


def linked(text: str, url: str | None) -> str:
    """글자에 원문 링크를 건다: `[글자](주소)` (send/mail_html.py가 링크로 그린다).

    12/8 미팅: 표에 출처 칸을 따로 두지 않고 제조사명·검사지시 제목을 누르면 원문이 열리게 한다.
    글자 속 "[가상]" 같은 대괄호 한 겹은 그대로 둔다. 짝이 안 맞는 대괄호와 주소의 괄호·공백은
    링크 모양이 깨지지 않게 바꾼다.
    주소가 없으면 글자 뒤에 "(출처 확인 필요)"를 붙인다 (draft/checks.py가 출처 누락으로 센다).
    """
    if not url:
        return f"{text} {LINK_MISSING}"
    name = text if _BALANCED.fullmatch(text) else text.replace("[", "(").replace("]", ")")
    for ch, code in (("(", "%28"), (")", "%29"), ("|", "%7C"), (" ", "%20")):
        url = url.replace(ch, code)  # 표 칸·링크 모양을 깨는 글자
    return f"[{name}]({url})"


LINK_MISSING = "(출처 확인 필요)"
# 링크 글자로 쓸 수 있는 모양: 대괄호는 한 겹까지, 짝이 맞게 (send/mail_html.py _NAMED와 같은 규칙)
_BALANCED = re.compile(r"(?:[^\[\]\n]|\[[^\[\]\n]*\])+")
_LINKED = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\(https?://[^\s<>\"'()]+\)")


def unlink(text: str) -> str:
    """linked()로 건 링크를 벗긴 글자 (같은 제목인지 비교용). 링크 없는 옛 글은 그대로."""
    return _LINKED.sub(r"\1", text).replace(f" {LINK_MISSING}", "")


def _own_mark(item: SelectedItem, customer_id: str | None) -> str:
    """고객사 메일: 그 고객사와 같은 제조사로 걸린 건이면 " 【귀사 수입 이력과 같은 제조사】"."""
    if customer_id and same_maker(item, customer_id):
        return " " + _text()["same_maker_mark_customer"]
    return ""


def _unfit_table(
    items: list[SelectedItem],
    names: dict[str, str],
    show_customers: bool,
    customer_id: str | None = None,
) -> list[str]:
    """부적합 표 (실제 메일: 제조국가 | 제조/수출회사 | 식품유형/품목명 | 위반 내역 | 관련 화주).

    출처 칸은 두지 않고 제조/수출회사 글자에 원문 링크를 건다 (12/8 미팅: 표가 넓어지지 않게).
    부적합일자 칸은 과거 메일처럼 두지 않는다 (섹션 제목에 부적합일자 기간이 있음, 12/3 KHW 결정).
    고객사 메일에는 관련 화주 칸이 없고,
    그 고객사와 같은 제조사 건은 제조/수출회사 칸에 표시를 붙인다.
    """
    t = _text()
    head: list[str] = list(t["table_columns"])
    if not show_customers:
        head.remove(t["table_customer_column"])
    rows = [f"   | {' | '.join(head)} |", f"   |{'---|' * len(head)}"]
    for i in items:
        e = i.extracted
        country = _cell(e.origin_country if e else None)
        cells = [
            # 제조국가는 굵게 (12/11 담당자 메일 = 정답지, 12/12 KHW)
            f"**{country}**" if country != MISSING else country,
            linked(_cell(e.maker if e else None), i.raw.url) + _own_mark(i, customer_id),
            _cell(_product(i)),
            _cell(e.violation if e else None),
        ]
        if show_customers:
            cells.append(_customers_cell(i, names))
        rows.append(f"   | {' | '.join(cells)} |")
    return rows


def _insp_text() -> dict[str, Any]:
    from app.b2_mail.report.service import config  # service가 이 모듈을 import하므로 늦게 부른다

    data: dict[str, Any] = config()["inspection"]
    return data


def open_period(item: SelectedItem) -> bool:
    """원문에 검사기간 날짜가 없는 검사지시 ('별도 해제 시 까지'로 쓰고 확인을 부탁한다)."""
    e = item.extracted
    return not (e and (e.period_start or e.period_end))


def period_text(item: SelectedItem) -> str:
    """검사기간 (과거 메일 9번 표기 "2026.11.23.~2026.12.31."). 날짜는 원문(추출) 값만 쓴다.

    시작·끝 모두 → "시작 ~ 끝" / 시작만 → "시작 ~ 별도 해제 시까지"
    / 끝만 → "확인 필요 ~ 끝" / 둘 다 없음 → "별도 해제 시 까지 (매 수입건 마다)".
    """
    t = _insp_text()
    e = item.extracted
    if e is None or open_period(item):
        return str(t["period_open"])
    if e.period_start and not e.period_end:
        return str(t["period_until"]).format(start=_dot(e.period_start))
    return f"{_dot(e.period_start)}~{_dot(e.period_end)}"


def _dot(d: date | None) -> str:
    """2026-11-23 → "2026.11.23." (과거 메일 모양). 없으면 "확인 필요"."""
    return f"{d.year}.{d.month:02d}.{d.day:02d}." if d else MISSING


def _insp_customers(item: SelectedItem, names: dict[str, str]) -> str:
    found = _customers(item, names)
    return _insp_text()["no_customer"] if found == "없음" else found


def _inspection_block(item: SelectedItem, names: dict[str, str], show_customers: bool) -> list[str]:
    """통관단계 검사지시 한 건 (과거 메일 형식: # 제목 / 1) 기간 / 2) 대상 표 / 3) 관련화주).

    제목 글자에 원문 링크를 걸고 따로 "출처:" 줄은 두지 않는다 (12/8 미팅).
    고객사 메일에는 3) 관련화주 줄이 없다.
    """
    t = _insp_text()
    lab = t["labels"]
    e = item.extracted
    head: list[str] = list(t["target_columns"])
    row = [
        _cell(e.origin_country if e else None),
        _cell((e.food_type_std or e.food_type_raw) if e else None),
        _cell(e.violation if e else None),
    ]
    lines = [
        f"   # {linked(item.raw.title or MISSING, item.raw.url)}",
        f"     {lab['period']} : {period_text(item)}",
        f"     {lab['targets']}",
        f"     | {' | '.join(head)} |",
        f"     |{'---|' * len(head)}",
        f"     | {' | '.join(row)} |",
    ]
    if show_customers:
        lines.append(f"     {lab['customers']} : {_insp_customers(item, names)}")
    return lines


def line(
    item: SelectedItem,
    names: dict[str, str],
    show_customers: bool,
    customer_id: str | None = None,
) -> str:
    """항목 한 줄. 부적합: 제조국가 / 제조·수출회사 / [식품유형] 품목명 / 위반 내역."""
    t = _text()
    e = item.extracted
    if show_customers:
        mark = t["same_maker_mark"] + " " if same_maker(item) else ""
    else:
        own = _own_mark(item, customer_id)
        mark = own.lstrip() + " " if own else ""
    head = f"   - {mark}[{_v(item.raw.posted_at)}] "
    cat = category_of(item)
    if e and cat in UNFIT:
        parts = [_v(e.origin_country), _v(e.maker), _product(item), f"위반 내역: {_v(e.violation)}"]
    elif e and cat in INSPECTION:
        parts = [
            _v(e.origin_country),
            _product(item),
            f"검사 항목: {_v(e.violation)}",
            f"검사 기간: {period_text(item)}",
        ]
    else:
        parts = [item.raw.title or MISSING]
    if show_customers:
        parts.append(f"관련 화주: {_customers(item, names)}")
    return head + " / ".join(parts) + f"\n     출처: {_v(item.raw.url)}"


def _pending_line(item: SelectedItem, names: dict[str, str]) -> str:
    cands = " / ".join(
        f"{names.get(m.customer_id, m.customer_id)} ({m.reason})" for m in _pending(item)
    )
    return (
        f"   - [{_v(item.raw.posted_at)}] {_product(item)} / 확인 전 후보: {cands}"
        f"\n     출처: {_v(item.raw.url)}"
    )


def _review_line(item: SelectedItem) -> str:
    reason = item.selection.ai_reason or MISSING
    return (
        f"   - [{_v(item.raw.posted_at)}] {_product(item)} / 사유: {reason}"
        f"\n     출처: {_v(item.raw.url)}"
    )


def _group(title: str, lines: list[str], empty: str | None) -> list[str]:
    """■ 제목 (N건) + 줄들. 비었을 때 empty가 있으면 그 문구를, 없으면 묶음을 통째로 뺀다."""
    if not lines and empty is None:
        return []
    return [f"  ■ {title} ({len(lines)}건)", *(lines or [f"     {empty}"])]


def _sorted(items: list[SelectedItem], customer_id: str | None = None) -> list[SelectedItem]:
    return sorted(items, key=lambda i: not same_maker(i, customer_id))  # 같은 제조사 건이 먼저


def _split(items: list[SelectedItem]) -> tuple[list[SelectedItem], ...]:
    unfit = [i for i in items if category_of(i) in UNFIT]
    insp = [i for i in items if category_of(i) in INSPECTION]
    other = [i for i in items if i not in unfit and i not in insp]
    return unfit, insp, other


def body_unfit(items: list[SelectedItem]) -> list[SelectedItem]:
    """담당자용 부적합 섹션에 들어갈 건: 고객사 판단이 확정된 부적합 (같은 제조사 먼저)."""
    unfit, _, _ = _split(items)
    return _sorted([i for i in unfit if confirmed_ids(i)])


def body_inspection(items: list[SelectedItem]) -> list[SelectedItem]:
    """담당자용 검사지시 섹션에 들어갈 건: 고객사 판단이 확정된 검사지시."""
    _, insp, _ = _split(items)
    return _sorted([i for i in insp if confirmed_ids(i)])


def render_unfit(
    items: list[SelectedItem],
    names: dict[str, str],
    empty: str,
    show_customers: bool = True,
    customer_id: str | None = None,
) -> str:
    """부적합 섹션 본문. show_customers=True: 담당자용(소개 문장·출처·관련 화주 칸).

    False: 고객사 메일 (그 고객사 항목만 받는다, 관련 화주 칸 없음). 고객사 메일에서
    부적합이 없으면 빈 글("")을 돌려준다 — 섹션을 뺀다. 담당자용은 늘 남기고 empty를 쓴다.
    그 밖의 관련 소식은 본문에 넣지 않는다(check_lines에만).
    """
    t = _text()
    if not show_customers:
        unfit, _, _ = _split(items)
        if not unfit:
            return ""
        return "\n".join(_unfit_table(_sorted(unfit, customer_id), names, False, customer_id))
    related = body_unfit(items)
    # 섹션 맨 위 "출처: 정보마루 …" 줄은 쓰지 않는다
    # (과거 메일에 없고 행마다 출처 링크가 있다, 12/5 대조)
    out = [f"  {s}" for s in t["intro"]]
    out += _unfit_table(related, names, True) if related else [f"   {empty}"]
    return "\n".join(out)


def render_inspection(
    items: list[SelectedItem], names: dict[str, str], show_customers: bool = True
) -> str:
    """검사지시 섹션 본문. 넣을 건이 없으면 빈 글("") — 섹션을 통째로 뺀다.

    담당자용은 확정된 건만, 고객사 메일은 받은 항목(그 고객사 건) 중 검사지시만.
    """
    t = _insp_text()
    _, insp, _ = _split(items)
    group = body_inspection(items) if show_customers else _sorted(insp)
    if not group:
        return ""
    out = [f"  {t['intro']}"]  # 출처는 건마다 (섹션 맨 위 출처 줄은 과거 메일에 없음)
    for i in group:
        out += ["", *_inspection_block(i, names, show_customers)]
    out += ["", *(f"  {s}" for s in t["footer"])]
    return "\n".join(out)


def check_lines(
    items: list[SelectedItem], names: dict[str, str], review: list[SelectedItem]
) -> list[str]:
    """화면 전용 확인 목록: 판단 확인 전, 맞지 않은 부적합·검사지시, 그 밖의 소식, 검토 필요."""
    t = _text()
    unfit, insp, other = _split(items)
    no_unfit = [i for i in unfit if not matched_ids(i)]
    no_insp = [i for i in insp if not matched_ids(i)]
    pending = [i for i in unfit + insp if _pending(i)]
    out: list[str] = []
    out += _group(t["group_unconfirmed"], [_pending_line(i, names) for i in pending], None)
    out += _group(t["group_unmatched_unfit"], [line(i, names, True) for i in no_unfit], None)
    out += _group(t["group_unmatched_inspection"], [line(i, names, True) for i in no_insp], None)
    out += _group(t["group_other"], [line(i, names, True) for i in other], None)
    out += _group(t["group_review"], [_review_line(i) for i in review], None)
    return out
