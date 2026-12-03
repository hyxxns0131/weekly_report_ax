"""B2-04·05 메일 본문 글 → HTML. Gmail에 붙여 넣었을 때 표·링크가 살아 있게 한다.

초안 본문은 일반 글이고 표는 `| 칸 | 칸 |` 줄로 되어 있다(report/section1_unfit.py).
- `|`로 시작하는 줄이 이어지면 표 하나로 묶는다. 첫 줄은 머리줄, `|---|` 줄은 건너뛴다.
- 나머지 줄은 글 그대로 두고 줄바꿈·앞 칸 띄우기만 살린다.
- 모든 글은 HTML 이스케이프한 뒤 넣는다.
- 긴 주소는 보이지 않게 하고 글자에 링크를 건다 (2차 미팅 12/2, "출처" 글자 링크 12/3 KHW 결정):
  - `출처: https://…` 줄, 주소만 있는 표 칸, 글 중간 주소 → "출처" 글자 링크
  - `출처: 수입식품정보마루 → 목록 https://…` → "수입식품정보마루 → 목록" 글자에 링크
- 표 칸 "[식품유형] 품목명"은 과거 메일처럼 "[식품유형]" 다음에 줄을 바꾼다.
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

TABLE_STYLE = "border-collapse:collapse;margin:4px 0 8px 0;font-size:13px"
CELL_STYLE = "border:1px solid #999;padding:4px 6px;vertical-align:top;max-width:320px"
HEAD_STYLE = CELL_STYLE + ";background:#f2f2f2;font-weight:bold;white-space:nowrap"
BODY_STYLE = "font-family:'Malgun Gothic',sans-serif;font-size:14px;line-height:1.6"


def _link(url: str, word: str) -> str:
    return f'<a href="{html.escape(url)}">{html.escape(word)}</a>'


def _inline(text: str) -> str:
    """이스케이프 + 글 중간 주소는 "출처" 글자 링크."""
    out: list[str] = []
    pos = 0
    for m in _URL.finditer(text):
        out.append(html.escape(text[pos : m.start()]))
        out.append(_link(m.group(0), LINK_WORD))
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
    return f"{html.escape(word)}: {_link(url, name)}"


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
            cells = "".join(f'<th style="{HEAD_STYLE}">{html.escape(c)}</th>' for c in _cells(row))
        else:
            cells = "".join(f'<td style="{CELL_STYLE}">{_cell_html(c)}</td>' for c in _cells(row))
        parts.append(f"<tr>{cells}</tr>")
    parts.append("</table>")
    return "".join(parts)


def _text_line(line: str) -> str:
    stripped = line.lstrip(" ")
    indent = "&nbsp;" * (len(line) - len(stripped))
    return indent + (_source_line(stripped) or _inline(stripped))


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
