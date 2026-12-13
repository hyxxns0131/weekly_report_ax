"""B2-04·05 메일 본문 글 → HTML. Gmail에 붙여 넣었을 때 표·링크가 살아 있게 한다.

초안 본문은 일반 글이고 표는 `| 칸 | 칸 |` 줄로 되어 있다(report/section1_unfit.py).
- `|`로 시작하는 줄이 이어지면 표 하나로 묶는다. 첫 줄은 머리줄, `|---|` 줄은 건너뛴다.
- 나머지 줄은 글 그대로 두고 줄바꿈·앞 칸 띄우기만 살린다.
- 모든 글은 HTML 이스케이프한 뒤 넣는다.
- 긴 주소는 보이지 않게 하고 글자에 링크를 건다 (2차 미팅 12/2, "출처" 글자 링크 12/3 KHW 결정):
  - `출처: https://…` 줄, 주소만 있는 표 칸, 글 중간 주소 → "출처" 글자 링크
  - `출처: 수입식품정보마루 → 목록 https://…` → "수입식품정보마루 → 목록" 글자에 링크
  - `[글자](https://…)` → 그 글자에 링크 (12/8 미팅: 부적합 표 제조사명, 검사지시 제목).
    글자 속 대괄호는 한 겹까지(예: "[가상] 제목"). 일반 글 복사본에서는 "글자 (주소)"로 푼다.
- 표 칸 "[식품유형] 품목명"은 과거 메일처럼 "[식품유형]" 다음에 줄을 바꾼다.
- 형광펜(12/3 KHW): `==글자==` → 노란 바탕. 칸 전체가 `==…==`이면 그 칸 바탕을 칠한다.
  같은 제조사 표시(【…같은 제조사】)가 든 표 행은 행 전체를 칠한다(과거 메일 2번).
  일반 글(text)에서는 `==` 표시를 지운다.
- 굵게 `**글자**`, 밑줄 `__글자__` (화면에서 Ctrl+B·Ctrl+U, 12/3 KHW).
- 칸 합치기(12/4 KHW, 과거 메일 2·8번): 칸에 `^`만 있으면 위 칸과, `<`만 있으면 왼쪽 칸과 합친다
  (rowspan·colspan). `|---|` 줄 위는 모두 머리줄(머리줄 2줄 가능).
  머리줄과 본문 행 사이는 합치지 않는다.
  위·왼쪽에 합칠 칸이 없으면 빈 칸으로 그린다. 합친 칸 색·글씨는 맨 위(맨 왼쪽) 칸을 따른다.
- 칸 안 줄바꿈(12/4 KHW, 과거 메일 8번): 칸 글자 속 ` // ` → 줄바꿈.
- 과거 메일 모양(12/3 KHW, 캡처 10통): 본문 10pt, 섹션 제목("1. 수입식품 부적합 내역")은 12pt 굵게,
  "# 제목" 줄과 검사지시 항목 이름("1) 검사기간" 등)은 굵게. 표는 머리줄 연한 초록·가운데 정렬,
  같은 제조사 행은 노란 바탕 + 빨간 글씨.
일반 글 본문(화면 글상자·text 메일)은 주소를 그대로 둔다. 글 → HTML 규칙은 이 파일 한 곳에만 둔다.
새 라이브러리 없이 표준 라이브러리만 쓴다.
"""

import html
import re

LINK_WORD = "출처"
UP = "^"  # 위 칸과 합치기
LEFT = "<"  # 왼쪽 칸과 합치기
# 칸에 기호 한 글자를 글자 그대로 쓰고 싶을 때: \^, \< (앞의 \는 메일에서 빠진다)
LITERAL = {"\\^": UP, "\\<": LEFT}
CELL_BR = " // "  # 칸 안 줄바꿈

_URL = re.compile(r"https?://[^\s<>\"']+")
# 이름 붙은 링크 "[글자](주소)". 글자 속 대괄호는 한 겹까지
# (report/section1_unfit.py linked와 같은 규칙)
_NAMED = re.compile(
    r"\[(?P<name>(?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\((?P<nurl>https?://[^\s<>\"'()]+)\)"
)
_LINKISH = re.compile(f"{_NAMED.pattern}|{_URL.pattern}")
_SEP = re.compile(r"^\|(\s*:?-+:?\s*\|)+$")
# "출처: 이름 https://…" (이름은 없어도 됨) 한 줄 전체
_SOURCE_LINE = re.compile(r"^(출처|근거):\s*(.*?)\s*(https?://[^\s<>\"']+)\s*$")
# 표 칸 "[식품유형] 품목명". 대괄호 안에 대괄호가 없을 때만 본다
# ("[[가상] 회사](주소)" 링크와 헷갈리지 않게)
_TYPE_CELL = re.compile(r"^(\[[^\[\]]+\])\s+(.+)$")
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
CELL_MAX = 320  # 표 칸 최대 너비(px). 넘는 글은 칸 안에서 줄을 바꾼다
CELL_STYLE = (
    "border:1px solid #999;padding:4px 6px;vertical-align:middle;text-align:center;"
    f"max-width:{CELL_MAX}px"
)
HEAD_STYLE = CELL_STYLE + f";background-color:{HEAD_BG};font-weight:bold;white-space:nowrap"
# 받는 쪽(네이버·다음·Outlook 등)이 style을 덜 읽어도 표 모양이 남게 예전 방식 속성도 같이 단다
# (12/8 2단계 복사 안정화). 바탕색은 짧은 background 대신 background-color로 쓴다.
TABLE_ATTRS = ' border="1" cellpadding="4" cellspacing="0"'
# 사진 자리 줄 "[사진: 무슨 사진]" → 점선 상자 (이미지는 Gmail에서 직접 넣는다, 12/9 KHW)
PHOTO = re.compile(r"^\[사진(?:\s*:\s*([^\]]*))?\]$")
PHOTO_STYLE = (
    "display:inline-block;border:1px dashed #999999;padding:6px 10px;"
    "color:#666666;background-color:#f5f5f5"
)
BODY_STYLE = "font-family:'Malgun Gothic',sans-serif;font-size:10pt;line-height:1.6"
TITLE_STYLE = "font-size:12pt;font-weight:bold"


def _link(url: str, word: str) -> str:
    return f'<a href="{html.escape(url)}">{html.escape(word)}</a>'


_MASK = re.compile("\x00(\\d+)\x00")  # 떼어 둔 주소 자리표

# 떼어 둔 주소: (주소, 링크 글자). 글자가 None이면 맨 주소 → "출처" 글자로 그린다.
Link = tuple[str, str | None]


def _mask_urls(text: str) -> tuple[str, list[Link]]:
    """주소(맨 주소, "[글자](주소)")를 자리표로 떼어 둔다.

    주소 속 ==·**·__는 꾸밈 표시로 읽지 않는다 (12/4 #92 리뷰).

    다만 "==출처 https://a.kr==" 처럼 앞에서 열린 꾸밈이 주소 바로 뒤에서 닫히면,
    그 닫는 표시는 주소가 아니라 꾸밈으로 본다.
    """
    # 자리표 글자(\x00)가 본문에 섞이면(붙여넣기 등) 없는 주소 번호를 찾다 멈추니 먼저 지운다
    text = text.replace("\x00", "")
    urls: list[Link] = []
    out: list[str] = []
    pos = 0
    for m in _LINKISH.finditer(text):
        if m.start() < pos:
            continue  # 앞 주소에서 떼어 낸 꾸밈 표시 자리 (이미 지나감)
        before = text[pos : m.start()]
        if m.group("name") is not None:
            out.append(before + f"\x00{len(urls)}\x00")
            urls.append((m.group("nurl"), m.group("name")))
            pos = m.end()
            continue
        url = m.group(0)
        opened = "".join(out) + before
        for mark in ("**", "==", "__"):
            if url.endswith(mark) and _open_count(opened, mark) % 2 == 1:
                url = url[: -len(mark)]
                break
        out.append(before + f"\x00{len(urls)}\x00")
        urls.append((url, None))
        pos = m.start() + len(url)
    out.append(text[pos:])
    return "".join(out), urls


def _open_count(text: str, mark: str) -> int:
    """자리표를 뺀 글에서 꾸밈 표시가 몇 번 나왔는지."""
    return _MASK.sub("", text).count(mark)


def _original(link: Link) -> str:
    url, word = link
    return url if word is None else f"[{word}]({url})"


def _unmask(text: str, urls: list[Link]) -> str:
    return _MASK.sub(lambda m: _original(urls[int(m.group(1))]), text)


def _inline(text: str) -> str:
    """이스케이프 + 글 중간 주소는 "출처" 글자 링크 + 형광펜·굵게·밑줄. 주소 안은 꾸미지 않는다."""
    masked, urls = _mask_urls(text)
    return _deco(masked, urls)


def _deco(text: str, urls: list[Link]) -> str:
    out: list[str] = []
    pos = 0
    for m in _DECO.finditer(text):
        out.append(_links(text[pos : m.start()], urls))
        inner = _deco(m.group(2), urls)
        mark = m.group(1)
        if mark == "==":
            out.append(f'<span style="background-color:{HIGHLIGHT}">{inner}</span>')
        elif mark == "**":
            out.append(f"<b>{inner}</b>")
        else:
            out.append(f"<u>{inner}</u>")
        pos = m.end()
    out.append(_links(text[pos:], urls))
    return "".join(out)


def _links(text: str, urls: list[Link]) -> str:
    """이스케이프 + 떼어 둔 주소 자리는 링크: 맨 주소는 "출처" 글자, "[글자](주소)"는 그 글자."""
    out: list[str] = []
    pos = 0
    for m in _MASK.finditer(text):
        out.append(html.escape(text[pos : m.start()]))
        url, word = urls[int(m.group(1))]
        out.append(_link(url, LINK_WORD if word is None else _plain(word)))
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


def _span(rs: int, cs: int) -> str:
    return (f' rowspan="{rs}"' if rs > 1 else "") + (f' colspan="{cs}"' if cs > 1 else "")


def _td(
    cell: str,
    row_hl: bool,
    same_maker: bool = False,
    rs: int = 1,
    cs: int = 1,
    wide: bool = False,
    pos: str = "",
) -> str:
    """표 칸 하나. 칸 전체 형광펜이거나 행 전체 형광펜이면 칸 바탕을 칠한다.

    wide: 글이 긴 열. Outlook(윈도우)은 max-width를 무시하므로 width 값도 같이 적어
    그 열이 CELL_MAX보다 넓어지지 않게 한다 (기업 요청: 표가 가로로 길어지지 않게).
    """
    m = _HL_CELL.match(cell)
    if m:
        cell = m.group(1).strip()
    hl = bool(m or row_hl)
    style = CELL_STYLE + (f";background-color:{HIGHLIGHT}" if hl else "")
    if same_maker:
        style += f";color:{SAME_MAKER_TEXT}"
    width = f' width="{CELL_MAX}"' if wide and cs == 1 else ""
    bg = f' bgcolor="{HIGHLIGHT}"' if hl else ""
    return f'<td{bg}{pos} style="{style}"{_span(rs, cs)}{width}>{_cell_html(cell)}</td>'


def _th(cell: str, rs: int = 1, cs: int = 1, pos: str = "") -> str:
    """머리줄 칸. 칸 전체 형광펜이면 바탕을 칠한다."""
    m = _HL_CELL.match(cell)
    style = HEAD_STYLE + (f";background-color:{HIGHLIGHT}" if m else "")
    text = m.group(1).strip() if m else cell
    inner = "<br>".join(html.escape(_plain(p)) for p in text.split(CELL_BR))
    bg = HIGHLIGHT if m else HEAD_BG
    return f'<th bgcolor="{bg}"{pos} style="{style}"{_span(rs, cs)}>{inner}</th>'


_MARKS = ("**", "__", "==")
_EDGE_MARKS = re.compile(r"^((?:\*\*|__|==)*)(.*?)((?:\*\*|__|==)*)$", re.S)


def _balanced(parts: list[str]) -> list[str]:
    """칸 안 줄바꿈( // )을 넘는 꾸밈(**·__·==)을 줄마다 닫고 다시 연다 (12/10 KHW).
    "**[구분] // 품목**"을 통째로 굵게 하면 줄마다 "**"가 하나씩만 남아
    글자로 보이던 것을 막는다.
    주소 속 "__" 등은 꾸밈 표시가 아니므로 셀 때 주소(맨 주소·[글자](주소))를 빼고 센다
    (#132 리뷰: "https://…/a__b"에 "__"가 덧붙어 링크가 깨지던 것)."""
    out: list[str] = []
    carry = ""
    for p in parts:
        p = carry + p
        bare = _LINKISH.sub(" ", p)
        open_marks = [m for m in _MARKS if bare.count(m) % 2]
        out.append(p + "".join(reversed(open_marks)))
        carry = "".join(open_marks)
    return out


def _pairs(marks: str) -> list[str]:
    return [marks[i : i + 2] for i in range(0, len(marks), 2)]


def _type_split(part: str) -> list[str]:
    """ "[제품구분] 품목명"은 두 줄로 보인다. 앞뒤 꾸밈(**…**)이 있어도 두 줄 모두에 꾸밈을 둔다."""
    m = _TYPE_CELL.match(part)
    if m:
        return [m.group(1), m.group(2)]
    e = _EDGE_MARKS.match(part)
    if e and e.group(1) and _pairs(e.group(1)) == _pairs(e.group(3))[::-1]:
        t = _TYPE_CELL.match(e.group(2))
        if t:
            return [
                f"{e.group(1)}{t.group(1)}{e.group(3)}",
                f"{e.group(1)}{t.group(2)}{e.group(3)}",
            ]
    return [part]


def _cell_html(cell: str) -> str:
    parts = [q for p in _balanced(cell.split(CELL_BR)) for q in _type_split(p)]
    return "<br>".join(_inline(p) for p in parts)


Pos = tuple[int, int]


def _text_px(cell: str) -> int:
    """칸 글이 메일에서 보이는 대략 너비(px, 10pt 기준): 가장 긴 줄의 한글·한자 13, 그 밖 7 + 여백.

    주소는 "출처" 글자로, "[글자](주소)"는 글자만, "[식품유형] 품목명"은 두 줄로 보이므로
    그 모양으로 잰다.
    """
    lines: list[str] = []
    for part in _URL.sub(LINK_WORD, _NAMED.sub(r"\g<name>", cell)).split(CELL_BR):
        m = _TYPE_CELL.match(part)
        lines += [m.group(1), m.group(2)] if m else [part]
    lines = [_plain(line) for line in lines]
    return max(sum(13 if ord(ch) > 0x2000 else 7 for ch in line) for line in lines) + 12


def _wide_cols(grid: list[list[str]], head: int, owner: list[list[Pos]]) -> set[int]:
    """본문 칸 중 글이 CELL_MAX보다 긴 칸이 있는 열 (합친 칸은 열 하나일 때만 센다)."""
    out: set[int] = set()
    for i in range(head, len(grid)):
        for j, c in enumerate(grid[i]):
            if owner[i][j] == (i, j) and c not in (UP, LEFT) and _text_px(c) > CELL_MAX:
                out.add(j)
    return out


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _is_sep(line: str) -> bool:
    return bool(_SEP.match(line.strip().replace(" ", "")))


def _split_table(rows: list[str]) -> tuple[list[str], int]:
    """(구분 줄을 뺀 표 줄들, 머리줄 수). `|---|` 줄 위는 모두 머리줄, 없으면 첫 줄만."""
    seps = [i for i, r in enumerate(rows) if _is_sep(r)]
    head = seps[0] if seps and seps[0] > 0 else 1
    return [r for r in rows if not _is_sep(r)], head


def _merge(grid: list[list[str]], head: int) -> tuple[list[list[Pos]], dict[Pos, list[int]]]:
    """칸마다 주인 칸(합친 칸의 맨 위·맨 왼쪽)과, 주인 칸의 [rowspan, colspan].

    합친 칸이 늘 네모가 되도록, 이미 옆으로 합친 칸에 `^`를 붙이거나 이미 위아래로 합친 칸에
    `<`를 붙이면 합치지 않고 빈 칸으로 둔다 (칸이 사라져 표가 어긋나지 않게).
    """
    owner: list[list[Pos]] = []
    span: dict[Pos, list[int]] = {}
    for i, row in enumerate(grid):
        owner.append([])
        for j, c in enumerate(row):
            o: Pos | None = None
            if c == UP and 0 < i != head and j < len(owner[i - 1]):
                up = owner[i - 1][j]
                if up[1] == j and span[up][1] == 1:  # 위 칸이 옆으로 합친 칸이 아닐 때만
                    o = up
            elif c == LEFT and j > 0:
                left = owner[i][j - 1]
                if left[0] == i:  # 왼쪽 칸이 위아래로 합친 칸이 아닐 때만
                    o = left
            if o is None:
                owner[i].append((i, j))
                span[(i, j)] = [1, 1]
                continue
            owner[i].append(o)
            oi, oj = o
            if c == UP:
                span[o][0] = i - oi + 1
            else:
                span[o][1] = j - oj + 1
    return owner, span


def _table(rows: list[str], start: int | None = None) -> str:
    """표 한 개. start(표 첫 줄의 본문 줄 번호)를 주면 미리보기용 위치 표시를 붙인다.

    data-start: 표 첫 줄 번호, 칸마다 data-r·data-c: 구분 줄을 뺀 행 번호(머리줄 0부터)·열 번호
    (화면 tableText.findTables의 [header, ...rows] 번호와 같다).
    """
    body, head = _split_table(rows)
    if not body:
        return ""
    grid = [_cells(r) for r in body]
    owner, span = _merge(grid, head)
    wide = _wide_cols(grid, head, owner)
    mark = f' data-start="{start}" data-heads="{head}"' if start is not None else ""
    parts = [f'<table{TABLE_ATTRS}{mark} style="{TABLE_STYLE}">']
    for i, row in enumerate(grid):
        same = i >= head and bool(_SAME_MAKER.search(body[i]))
        cells: list[str] = []
        for j, c in enumerate(row):
            if owner[i][j] != (i, j):
                continue  # 위·왼쪽 칸에 합쳐진 칸
            c = "" if c in (UP, LEFT) else LITERAL.get(c, c)  # 합칠 칸이 없는 기호는 빈 칸
            rs, cs = span[(i, j)]
            pos = f' data-r="{i}" data-c="{j}"' if start is not None else ""
            cells.append(
                _th(c, rs, cs, pos) if i < head else _td(c, same, same, rs, cs, j in wide, pos)
            )
        parts.append(f"<tr>{''.join(cells)}</tr>")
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
    photo = PHOTO.match(stripped.rstrip())
    if photo:  # 사진 자리 (12/9 KHW): 붙여 넣은 뒤 Gmail에서 사진으로 바꾼다
        what = (photo.group(1) or "").strip()
        label = "📷 사진 넣을 자리" + (f": {html.escape(what)}" if what else "")
        return indent + f'<span style="{PHOTO_STYLE}">{label}</span>'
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


def _plain_table(rows: list[str]) -> list[str]:
    """복사용 일반 글의 표: `^` 칸은 위 칸 글자로 채우고 `<` 칸은 비운다. 칸 안 줄바꿈은 " / "."""
    seps = [i for i, r in enumerate(rows) if _is_sep(r)]
    head = seps[0] if seps and seps[0] > 0 else 1
    out: list[str] = []
    prev: list[str] = []
    n = 0  # 구분 줄을 뺀 행 번호
    for r in rows:
        if _is_sep(r):
            out.append(r)
            continue
        indent = r[: len(r) - len(r.lstrip())]
        cells = _cells(r)
        filled: list[str] = []
        for j, c in enumerate(cells):
            if c == UP and n != head and j < len(prev):
                c = prev[j]
            elif c in (UP, LEFT):
                c = ""
            filled.append(LITERAL.get(c, c))
        prev = filled
        n += 1
        text = " | ".join(_plain_links(_plain(c)).replace(CELL_BR, " / ") for c in filled)
        out.append(f"{indent}| {text} |")
    return out


def _plain_links(text: str) -> str:
    """일반 글 복사본: "[글자](주소)" → "글자 (주소)" (주소를 잃지 않게)."""
    return _NAMED.sub(r"\g<name> (\g<nurl>)", text)


def to_plain(body: str) -> str:
    """일반 글 본문(복사용 text): 꾸밈 표시를 지우고, 합친 칸·칸 안 줄바꿈을 글로 푼다."""
    out: list[str] = []
    table: list[str] = []
    for line in body.replace("\r\n", "\n").split("\n"):
        if line.strip().startswith("|"):
            table.append(line)
            continue
        if table:
            out.extend(_plain_table(table))
            table = []
        out.append(_plain_links(_plain(line)))
    if table:
        out.extend(_plain_table(table))
    return "\n".join(out)


def to_html(body: str, marks: bool = False) -> str:
    """일반 글 본문 → HTML 문서 한 개.

    marks: 메일 모양에서 바로 고치기(3단계) 화면용. 글 줄은 data-line(본문 줄 번호)을 단 span으로
    (섹션 제목은 data-kind="title", 사진 자리는 data-kind="photo"),
    표는 data-start·칸마다 data-r·data-c를 단다. 모양(글자·색·표)은 그대로라 복사본과 같아 보인다.
    """
    lines = body.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    table: list[str] = []
    start = 0
    for i, line in enumerate(lines):
        if line.strip().startswith("|"):
            if not table:
                start = i
            table.append(line)
            continue
        if table:
            out.append(_table(table, start if marks else None))
            table = []
        text = _text_line(line)
        if marks:
            # 섹션 제목·사진 자리 줄은 화면에서 한 줄씩 고정, 나머지 글 줄은 덩어리로 고친다 (12/10)
            kind = (
                ' data-kind="title"'
                if text.startswith(f'<span style="{TITLE_STYLE}">')
                else ' data-kind="photo"'
                if PHOTO.match(line.strip())
                else ""
            )
            text = f'<span data-line="{i}"{kind}>{text or "&nbsp;"}</span>'
        out.append(text + "<br>")
    if table:
        out.append(_table(table, start if marks else None))
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8"></head>'
        f'<body><div style="{BODY_STYLE}">{"".join(out)}</div></body></html>'
    )
