"""B2-02 담당자용 주간 요약 메일 초안 (DESIGN.md 10-1, 실제 예시 11월 4주차 메일).

- 본문 = 도입 문장 + 보고서 섹션들. 수신자·인사·보내는 사람·"감사합니다"는 넣지 않는다
  (Gmail 명함·서명이 붙인다. 2차 미팅·과거 메일 10통, 12/3 KHW 결정).
- 문구는 config/b2/mail.json의 staff_body에서만 고친다.
- 검토 필요·법령 대조 불일치 건수는 메일로 나가면 안 되므로 본문에 넣지 않고
  warnings()로 초안 경고에만 담는다.
"""

import re
from typing import Any

from app.b2_mail.report.service import ReportOut
from app.core.period import shown_period


def _mmdd(d: object) -> str:
    s = str(d)
    return f"{s[5:7]}/{s[8:10]}"


def subject(out: ReportOut, template: str) -> str:
    r = out.report
    # 실제 메일 제목은 연도 없이 "11월 4주차" (12/5 KHW 확인)
    month_week = re.sub(r"^\d{4}년\s*", "", r.week_label)
    start, end = shown_period(r.period_end)  # 표기 기간 첫 평일~마지막 평일 (core/period.py)
    return template.format(
        week_label=r.week_label,
        month_week=month_week,
        period=f"{_mmdd(start)}~{_mmdd(end)}",
    )


def body(out: ReportOut, cfg: dict[str, Any]) -> str:
    intro = cfg["staff_body"]["intro"].format(week_label=out.report.week_label)
    return "\n\n".join([intro, out.text])


def warnings(out: ReportOut, crosscheck_issues: int, cfg: dict[str, Any]) -> list[str]:
    t = cfg["staff_warnings"]
    found: list[str] = []
    if out.review_needed:
        found.append(t["review_needed"].format(count=out.review_needed))
    if crosscheck_issues:
        found.append(t["crosscheck_mismatch"].format(count=crosscheck_issues))
    return found
