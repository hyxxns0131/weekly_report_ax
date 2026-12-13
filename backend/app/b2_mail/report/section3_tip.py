"""섹션 3 오늘의 팁 (B2-07, RULES.md 12장). 근거 없는 팁은 넣지 않는다.

- 근거 있음 = "근거:" 또는 "출처:"로 시작하는 줄 + 링크(http…)가 팁 글 안에 모두 있음.
- 팁이 없거나 근거가 없으면 섹션을 뺀다(빈 글). 이유는 담당자 확인용(check_lines)에 적는다.
- "최신본 확인 필요"가 남아 있으면 넣되 담당자 확인용에 알린다.
- 문구는 config/b2/report.json의 "section3"에만 둔다.
"""

import re
from typing import Any

from app.core import masking

LINK = re.compile(r"https?://\S+")
# 12/8 전 근거 줄 모양 "국가법령정보센터: https://…" (사이트 이름 + 콜론 + 주소만 있는 줄)
_SITE_LINE = re.compile(r"^(?P<name>[^\s:][^:]{0,29}?)\s*:\s*(?P<url>https?://\S+)$")


def _site_to_source(line: str) -> str:
    """'사이트: 주소' 줄 → '출처: 사이트 주소' (메일에서 사이트 이름에 링크가 걸리게, 12/8 미팅).

    예전에는 "국가법령정보센터: 출처"처럼 "출처" 두 글자에만 링크가 걸렸다.
    "출처:"·"근거:"로 시작하는 줄은 그대로 둔다.
    """
    m = _SITE_LINE.match(line)
    if not m or m.group("name") in _text()["basis_markers"]:
        return line
    return f"출처: {m.group('name')} {m.group('url')}"


def _text() -> dict[str, Any]:
    from app.b2_mail.report.service import config  # service가 이 모듈을 import하므로 늦게 부른다

    data: dict[str, Any] = config()["section3"]
    return data


_TOKEN = re.compile(r"\[C\d{3,}\]")  # masking.token() 모양


def hide_customers(tip: str | None, names: masking.NameMap) -> tuple[str | None, bool]:
    """고객사 메일용 팁: 고객사 이름을 '해당 화주'로 바꾼다.

    팁은 모든 고객사에 같이 가는 글이라 다른 고객사 이름이 나가면 안 된다 (12/10 KHW).

    담당자용 요약은 이 함수를 쓰지 않는다(실제 이름 그대로). 바꾼 게 있으면 True.
    """
    if not tip:
        return tip, False
    masked = masking.mask(tip, names)
    if masked == tip:
        return tip, False
    return _TOKEN.sub(_text()["customer_hidden"], masked), True


def has_basis(tip: str | None) -> bool:
    """팁에 근거 줄("근거:"/"출처:")과 링크가 모두 있는지."""
    if not tip:
        return False
    markers = tuple(_text()["basis_markers"])
    has_line = any(ln.strip().startswith(markers) for ln in tip.splitlines())
    return has_line and LINK.search(tip) is not None


def _body(tip: str) -> list[str]:
    """담당자가 쓴 줄바꿈·빈 줄을 그대로 둔다. 앞에 "- "를 붙이지 않는다.

    과거 메일 9·10번 모양: "1) …" 빈 줄 "2) …". 빈 줄이 여러 개 이어지면 하나로 줄인다.
    """
    out: list[str] = []
    for ln in tip.strip().splitlines():
        if ln.strip():
            out.append(f"   {_site_to_source(ln.strip())}")
        elif out and out[-1]:
            out.append("")
    return out


def render(tip: str | None) -> str:
    """본문만 만든다 (담당자용·고객사 메일 공통).

    팁이 없거나 근거 없는 팁이면 빈 글("") — 섹션을 통째로 뺀다(과거 메일 8번).
    """
    if not (tip and has_basis(tip)):
        return ""
    return "\n".join([f"   {_text()['intro']}", "", *_body(tip)])  # 소개 문장 뒤 빈 줄 (과거 메일)


def check_lines(tip: str | None) -> list[str]:
    """담당자 확인용(발송 전 삭제): 팁 없음, 근거 없음, 최신본 확인 필요."""
    t = _text()
    if not tip:
        return [f"  ■ {t['check_no_tip']}"]
    if not has_basis(tip):
        return [f"  ■ {t['check_no_basis']}"]
    if t["latest_marker"] in tip:
        return [f"  ■ {t['check_latest']}"]
    return []
