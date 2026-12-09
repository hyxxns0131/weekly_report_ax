"""초안 경고 (AGENTS.md 7-6, RULES.md 11-5): 출처 누락 · 다른 고객사명 · 원문에 없는 숫자."""

import re

from app.b2_mail.report.section1_unfit import LINK_MISSING
from app.b2_mail.send.mail_html import PHOTO
from app.core.period import shown_period
from app.core.schema import WeeklySelection

NUM = re.compile(r"\d+(?:[.,]\d+)?")
# 링크 안 숫자는 주소 일부라 검출값·날짜·고시번호가 아니다 (7-6 검사 대상 아님).
URL = re.compile(r"https?://\S+")
ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")

MISSING_SOURCE = "출처 누락"
OTHER_CUSTOMER = "다른 고객사명 포함"
UNKNOWN_NUMBER = "원문에 없는 숫자"
NOT_CHECKED = "고친 본문을 검사하지 못했습니다"
PHOTO_LEFT = "사진 자리 남음 (Gmail에 붙여 넣은 뒤 사진으로 바꿔 주세요)"
# 출처 말고 다른 칸의 '확인 필요' (법령 대상 제품·조건, 팁 근거 등, 12/9 KHW)
MISSING_LEFT = "'확인 필요' 남음"
# 본문 검사에서 나온 경고. 본문이 바뀌면 이것만 지우고 다시 검사한다 (다른 경고는 그대로).
BODY_CHECK_PREFIXES = (
    MISSING_SOURCE,
    OTHER_CUSTOMER,
    UNKNOWN_NUMBER,
    NOT_CHECKED,
    PHOTO_LEFT,
    MISSING_LEFT,
)


def corpus(ws: WeeklySelection) -> str:
    shown = shown_period(ws.period_end)  # 메일 부적합일자 월~금 (core/period.py)
    parts = [ws.week_label, str(ws.period_start), str(ws.period_end), *map(str, shown)]
    for i in ws.items:
        parts += [i.raw.title, i.raw.body, str(i.raw.posted_at or ""), i.raw.url or ""]
        if i.extracted:
            parts += [str(v) for v in i.extracted.model_dump().values() if v]
    for c in ws.law_changes:
        parts += [str(v) for v in c.model_dump().values() if v]
    text = "\n".join(parts)
    # 메일은 날짜를 과거 메일 모양 "2026.11.23."로 쓴다 (검사기간). 같은 날짜라 원문 숫자로 본다.
    return text + "\n" + ISO_DATE.sub(r"\1.\2.\3.", text)


def check(body: str, ws: WeeklySelection, other_customer_names: list[str]) -> list[str]:
    warnings: list[str] = []
    # "출처: 확인 필요" 줄 + 링크를 걸 주소가 없던 제조사명·검사지시 제목 (12/8 미팅)
    missing = body.count("출처: 확인 필요") + body.count(LINK_MISSING)
    if missing:
        warnings.append(f"{MISSING_SOURCE} {missing}건")
    left = [
        ln.strip()
        for ln in body.splitlines()
        if "확인 필요" in ln and "출처: 확인 필요" not in ln and LINK_MISSING not in ln
    ]
    if left:
        where = ", ".join(_short_line(ln) for ln in left[:3])
        warnings.append(
            f"{MISSING_LEFT} {len(left)}줄: {where} (메일에 그대로 나가요. 채우거나 지워 주세요)"
        )
    for name in other_customer_names:
        if name and name in body:
            warnings.append(f"{OTHER_CUSTOMER}: {name}")
    src = corpus(ws)
    unknown = sorted({n for n in NUM.findall(URL.sub(" ", body)) if len(n) >= 2 and n not in src})
    if unknown:
        warnings.append(f"{UNKNOWN_NUMBER}: " + ", ".join(unknown[:5]))
    photos = sum(1 for line in body.splitlines() if PHOTO.match(line.strip()))
    if photos:
        warnings.append(f"{PHOTO_LEFT} {photos}곳")
    return warnings


def _short_line(ln: str) -> str:
    """경고에 보여 줄 줄 앞부분 (링크 주소·표시 기호 빼고 25자)."""
    ln = re.sub(r"\]\([^)]*\)", "]", ln).replace("[", "").replace("]", "")
    ln = re.sub(r"[*_=#|]", "", ln).strip()
    return f"'{ln[:25]}…'" if len(ln) > 25 else f"'{ln}'"


def other_warnings(warnings: list[str]) -> list[str]:
    """본문 검사 경고를 뺀 나머지(고객사 판단 후보·대상 제외 등)."""
    return [w for w in warnings if not w.startswith(BODY_CHECK_PREFIXES)]


def not_checked(reason: str) -> str:
    return f"{NOT_CHECKED} ({reason}). 다시 저장하거나 초안을 다시 만들어 주세요"
