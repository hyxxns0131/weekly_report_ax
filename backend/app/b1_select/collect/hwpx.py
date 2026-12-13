"""한글 hwpx 첨부 → 글자 (B1-06 뉴스레터 등). 새 라이브러리 없이 표준 zipfile로 읽는다.

hwpx는 zip 안에 Contents/section0.xml, section1.xml …이 있고 글자는 <hp:t> 안에 있다.
문단(<hp:p>) 하나를 한 줄로 만든다. 표 칸도 문단이라 칸마다 한 줄이 된다.
옛 hwp(바이너리)·pdf는 읽지 않는다(HwpxError).
"""

import html
import io
import re
import zipfile

SECTION = re.compile(r"Contents/section(\d+)\.xml$")
PARA = re.compile(r"<hp:p\b.*?</hp:p>", re.S)
TEXT = re.compile(r"<hp:t(?:\s[^>]*)?>([^<]*)</hp:t>")


class HwpxError(Exception):
    pass


def text(data: bytes) -> str:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise HwpxError("hwpx(zip) 형식이 아님") from e
    sections = sorted((int(m.group(1)), n) for n in z.namelist() if (m := SECTION.search(n)))
    if not sections:
        raise HwpxError("본문(Contents/section*.xml)이 없음")
    lines: list[str] = []
    for _, name in sections:
        xml = z.read(name).decode("utf-8", errors="replace")
        for p in PARA.findall(xml):
            line = html.unescape("".join(TEXT.findall(p))).strip()
            if line:
                lines.append(line)
    return "\n".join(lines)
