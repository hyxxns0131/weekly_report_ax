"""B2-04·05 메일 본문 글 → HTML. Gmail에 붙여 넣었을 때 표·링크가 살아 있게 한다.

초안 본문은 일반 글이고 표는 `| 칸 | 칸 |` 줄로 되어 있다(report/section1_unfit.py).
- `|`로 시작하는 줄이 이어지면 표 하나로 묶는다. 첫 줄은 머리줄, `|---|` 줄은 건너뛴다.
- 나머지 줄은 글 그대로 두고 줄바꿈·앞 칸 띄우기만 살린다.
- 모든 글은 HTML 이스케이프한 뒤 넣는다.
- 긴 주소는 보이지 않게 하고 글자에 링크를 건다 (2차 미팅 12/2, "출처" 글자 링크 12/3 KHW 결정):
  - `출처: https://…` 줄, 주소만 있는 표 칸, 글 중간 주소 → "출처" 글자 링크
  - `출처: 수입식품정보마루 → 목록 https://…` → "수입식품정보마루 → 목록" 글자에 링크
- 표 칸 "[식품유형] 품목명"은 과거 메일처럼 "[식품유형]" 다음에 줄을 바꾼다.
- 형광펜(12/3 KHW): `==글자==` → 노란 바탕. 칸 전체가 `==…==`이면 그 칸 바탕을 칠한다.
  같은 제조사 표시(【…같은 제조사】)가 든 표 행은 행 전체를 칠한다(과거 메일 2번).
  일반 글(text)에서는 `==` 표시를 지운다.
- 굵게 `**글자**`, 밑줄 `__글자__` (화면에서 Ctrl+B·Ctrl+U, 12/3 KHW).
- 과거 메일 모양(12/3 KHW, 캡처 10통): 본문 10pt, 섹션 제목("1. 수입식품 부적합 내역")은 12pt 굵게,
  "# 제목" 줄과 검사지시 항목 이름("1) 검사기간" 등)은 굵게. 표는 머리줄 연한 초록·가운데 정렬,
  같은 제조사 행은 노란 바탕 + 빨간 글씨.
일반 글 본문(화면 글상자·text 메일)은 주소를 그대로 둔다. 글 → HTML 규칙은 이 파일 한 곳에만 둔다.
새 라이브러리 없이 표준 라이브러리만 쓴다.
"""

import html
import re

LINK_WORD = "출처"

_URL = re.compile(r"https?://[^\s<>\"']+")
_SEP = re.compile(r"^\|(\s*:?-+:?\s*\|)+$")
# "출처: 이름 https://…" (이름은 없어도 됨) 한 줄 전체
_SOURCE_LINE = re.compile(r"^(출처|근거):\s*(.*?)\s*(https?://[^\s<>\"']+)\s*$")
# 표 칸 "[식품유형] 품목명"
_TYPE_CELL = re.compile(r"^(\[[^\]]+\])\s+(.+)$")
# 형광펜: "==글자==" (한 줄 안), 칸 전체 "==…==" (빈 칸 "====" 포함)
_HL = re.compile(r"==(.+?)==")
# 글 꾸밈: 형광펜 ==, 굵게 **, 밑줄 __ (서로 안에 넣을 수 있다)
_DECO = re.compile(r"(==|\*\*|__)(.+?)\1")
_HL_CELL = re.compile(r"^==(.*)==$")
_SAME_MAKER = re.compile(r"【[^】]*같은 제조사[^】]*】")
HIGHLIGHT = "#ffff00"
SAME_MAKER_TEXT = "#c00000"  # 같은 제조사 행 글자 (과거 메일 2번)
HEAD_BG = "#e2efda"  # 표 머리줄 연한 초록 (과거 메일 1·2·3·5·9번)

TABLE_STYLE = "border-collapse:collapse;margin:4px 0 8px 0;font-size:10pt"
CELL_STYLE = (
    "border:1px solid #999;padding:4px 6px;vertical-align:middle;text-align:center;max-width:320px"
)
HEAD_STYLE = CELL_STYLE + f";background:{HEAD_BG};font-weight:bold;white-space:nowrap"
BODY_STYLE = "font-family:'Malgun Gothic',sans-serif;font-size:10pt;line-height:1.6"
TITLE_STYLE = "font-size:12pt;font-weight:bold"


def _link(url: str, word: str) -> str:
    return f'<a href="{html.escape(url)}">{html.escape(word)}</a>'


_MASK = re.compile("\x00(\\d+)\x00")  # 떼어 둔 주소 자리표


def _mask_urls(text: str) -> tuple[str, list[str]]:
    """주소를 자리표로 떼어 둔다. 주소 속 ==·**·__는 꾸밈 표시로 읽지 않는다 (12/4 #92 리뷰).

    다만 "==출처 https://a.kr==" 처럼 앞에서 열린 꾸밈이 주소 바로 뒤에서 닫히면,
    그 닫는 표시는 주소가 아니라 꾸밈으로 본다.
    """
    urls: list[str] = []
    out: list[str] = []
    pos = 0
    for m in _URL.finditer(text):
        url = m.group(0)
        before = text[pos : m.start()]
        opened = "".join(out) + before
        for mark in ("**", "==", "__"):
            if url.endswith(mark) and _open_count(opened, mark) % 2 == 1:
                url = url[: -len(mark)]
                break
        out.append(before + f"\x00{len(urls)}\x00")
        urls.append(url)
        pos = m.start() + len(url)
    out.append(text[pos:])
    return "".join(out), urls


def _open_count(text: str, mark: str) -> int:
    """자리표를 뺀 글에서 꾸밈 표시가 몇 번 나왔는지."""
    return _MASK.sub("", text).count(mark)


def _unmask(text: str, urls: list[str]) -> str:
    return _MASK.sub(lambda m: urls[int(m.group(1))], text)


def _inline(text: str) -> str:
    """이스케이프 + 글 중간 주소는 "출처" 글자 링크 + 형광펜·굵게·밑줄. 주소 안은 꾸미지 않는다."""
    masked, urls = _mask_urls(text)
    return _deco(masked, urls)


def _deco(text: str, urls: list[str]) -> str:
    out: list[str] = []
    pos = 0
    for m in _DECO.finditer(text):
        out.append(_links(text[pos : m.start()], urls))
        inner = _deco(m.group(2), urls)
        mark = m.group(1)
        if mark == "==":
            out.append(f'<span style="background:{HIGHLIGHT}">{inner}</span>')
        elif mark == "**":
            out.append(f"<b>{inner}</b>")
        else:
            out.append(f"<u>{inner}</u>")
        pos = m.end()
    out.append(_links(text[pos:], urls))
    return "".join(out)


def _links(text: str, urls: list[str]) -> str:
    """이스케이프 + 떼어 둔 주소 자리는 "출처" 글자 링크."""
    out: list[str] = []
    pos = 0
    for m in _MASK.finditer(text):
        out.append(html.escape(text[pos : m.start()]))
        out.append(_link(urls[int(m.group(1))], LINK_WORD))
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return "".join(out)


def _source_line(text: str) -> str | None:
    """`출처: (이름) 주소` 줄이면 링크 글자로, 아니면 None."""
    m = _SOURCE_LINE.match(text)
    if not m:
        return None
    word, name, url = m.groups()
    if not name:
        return _link(url, word)  # "출처: https://…" → "출처"
    return f"{html.escape(word)}: {_link(url, _plain(name))}"


def _td(cell: str, row_hl: bool, same_maker: bool = False) -> str:
    """표 칸 하나. 칸 전체 형광펜이거나 행 전체 형광펜이면 칸 바탕을 칠한다."""
    m = _HL_CELL.match(cell)
    if m:
        cell = m.group(1).strip()
    style = CELL_STYLE + (f";background:{HIGHLIGHT}" if m or row_hl else "")
    if same_maker:
        style += f";color:{SAME_MAKER_TEXT}"
    return f'<td style="{style}">{_cell_html(cell)}</td>'


def _th(cell: str) -> str:
    """머리줄 칸. 칸 전체 형광펜이면 바탕을 칠한다."""
    m = _HL_CELL.match(cell)
    style = HEAD_STYLE + (f";background:{HIGHLIGHT}" if m else "")
    return f'<th style="{style}">{html.escape(m.group(1).strip() if m else _plain(cell))}</th>'


def _cell_html(cell: str) -> str:
    m = _TYPE_CELL.match(cell)
    if m:
        return f"{html.escape(m.group(1))}<br>{_inline(m.group(2))}"
    return _inline(cell)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _table(rows: list[str]) -> str:
    body = [r for r in rows if not _SEP.match(r.strip().replace(" ", ""))]
    if not body:
        return ""
    parts = [f'<table style="{TABLE_STYLE}">']
    for i, row in enumerate(body):
        if i == 0:
            cells = "".join(_th(c) for c in _cells(row))
        else:
            same = bool(_SAME_MAKER.search(row))
            cells = "".join(_td(c, same, same) for c in _cells(row))
        parts.append(f"<tr>{cells}</tr>")
    parts.append("</table>")
    return "".join(parts)


def _layout() -> tuple[list[str], list[str]]:
    """(섹션 이름들, 검사지시 항목 이름들) — config/b2/report.json."""
    from app.b2_mail.report.service import config  # report가 send를 부르지 않으므로 순환 없음

    c = config()
    return list(c["section_names"].values()), list(c["inspection"]["labels"].values())


def _text_line(line: str) -> str:
    stripped = line.lstrip(" ")
    indent = "&nbsp;" * (len(line) - len(stripped))
    names, labels = _layout()
    head = re.match(r"\d+\.\s+(.*)$", stripped)
    if not indent and head and any(head.group(1).startswith(n) for n in names):
        return f'<span style="{TITLE_STYLE}">{_inline(stripped)}</span>'  # 섹션 제목
    if stripped.startswith("# "):
        return indent + f"<b>{_inline(stripped)}</b>"  # "# 제목" 줄
    for label in labels:
        if stripped.startswith(label):
            rest = stripped[len(label) :]
            colon = re.match(r"\s*:", rest)
            cut = len(label) + (colon.end() if colon else 0)
            return indent + f"<b>{_inline(stripped[:cut])}</b>{_inline(stripped[cut:])}"
    return indent + (_source_line(stripped) or _inline(stripped))


def _plain(text: str) -> str:
    """형광펜·굵게·밑줄 표시(==, **, __)를 뺀 글. 주소 안 글자는 그대로 둔다."""
    text, urls = _mask_urls(text)
    prev = None
    while prev != text:  # 겹쳐 쓴 표시도 모두 벗긴다
        prev, text = text, _DECO.sub(r"\2", text)
    return _unmask(text.replace("====", ""), urls)


def to_plain(body: str) -> str:
    """일반 글 본문(복사용 text): 형광펜 표시만 지운다."""
    return "\n".join(_plain(line) for line in body.replace("\r\n", "\n").split("\n"))


def to_html(body: str) -> str:
    """일반 글 본문 → HTML 문서 한 개."""
    lines = body.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    table: list[str] = []
    for line in lines:
        if line.strip().startswith("|"):
            table.append(line)
            continue
        if table:
            out.append(_table(table))
            table = []
        out.append(_text_line(line) + "<br>")
    if table:
        out.append(_table(table))
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8"></head>'
        f'<body><div style="{BODY_STYLE}">{"".join(out)}</div></body></html>'
    )
