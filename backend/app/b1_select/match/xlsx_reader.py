"""엑셀(xlsx) 읽기 — 표준 라이브러리(zipfile·정규식)만 쓴다. 새 라이브러리를 더하지 않으려고 둔다.

값만 읽는다(수식은 저장된 결과값). 탭 이름 → 행 목록(각 행은 칸 위치 → 문자열).
"""

import html
import io
import re
import zipfile

Rows = list[dict[int, str]]

_SHEET = re.compile(r'<sheet\b[^>]*?name="([^"]*)"[^>]*?r:id="([^"]*)"')
_REL = re.compile(r'<Relationship\b[^>]*?Id="([^"]*)"[^>]*?Target="([^"]*)"')
_ROW = re.compile(r"<row\b[^>]*>(.*?)</row>", re.S)
_CELL = re.compile(r'<c\b[^>]*?r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', re.S)
_T = re.compile(r"<t\b[^>]*>(.*?)</t>", re.S)
_V = re.compile(r"<v>(.*?)</v>", re.S)


def _col(ref: str) -> int:
    n = 0
    for ch in ref:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _shared(z: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    x = z.read("xl/sharedStrings.xml").decode("utf-8")
    return [html.unescape("".join(_T.findall(si))) for si in re.findall(r"<si>(.*?)</si>", x, re.S)]


def _rows(xml: str, shared: list[str]) -> Rows:
    out: Rows = []
    for body in _ROW.findall(xml):
        row: dict[int, str] = {}
        for ref, attrs, inner in _CELL.findall(body):
            if not inner:
                continue
            v = _V.search(inner)
            if 't="s"' in attrs and v:
                val = shared[int(v.group(1))]
            elif 't="inlineStr"' in attrs:
                val = html.unescape("".join(_T.findall(inner)))
            elif v:
                val = html.unescape(v.group(1))
            else:
                continue
            if val.strip():
                row[_col(ref)] = val.strip()
        out.append(row)
    return out


def read_xlsx(data: bytes) -> dict[str, Rows]:
    """{탭 이름: 행 목록}. xlsx가 아니면 ValueError."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ValueError("xlsx 파일이 아닙니다") from e
    shared = _shared(z)
    book = z.read("xl/workbook.xml").decode("utf-8")
    rels = dict(_REL.findall(z.read("xl/_rels/workbook.xml.rels").decode("utf-8")))
    out: dict[str, Rows] = {}
    for name, rid in _SHEET.findall(book):
        target = rels.get(rid, "").lstrip("/")
        path = target if target.startswith("xl/") else f"xl/{target}"
        if path in z.namelist():
            out[html.unescape(name)] = _rows(z.read(path).decode("utf-8"), shared)
    return out
