"""B2-01 주간 보고서 조립 (과거 메일 10통 형식).

- 섹션은 상자 4개: 부적합(unfit) · 통관단계 검사지시(inspection) · 법령(law) · 검역 정보(tip).
  부적합은 늘 맨 위, 나머지는 담당자가 정한 순서(section_order, 없으면 report.json 기본값).
  내용이 없는 섹션은 통째로 빼고, 남은 섹션에 1. 2. 3. 번호를 순서대로 붙인다(compose).
- 각 섹션 파일은 본문(render)과 담당자 확인 목록(check_lines)을 따로 돌려준다.
- text = 메일로 나가는 본문(섹션 1~3)만. 확인 목록은 text에 넣지 않고 check 칸에 따로 담는다.
  check는 보고서 화면(ReportPreview)에만 보이고 메일 초안에는 들어가지 않는다.
  확인·확정은 b1 화면(수집·선별, 고객사 판단)에서 하고 보고서를 다시 조립한다.
- 문구·섹션 이름은 config/b2/report.json에만 둔다 (Jinja2 템플릿은 쓰지 않음, 4단계 결정).
"""

import json
from datetime import date
from typing import Any

from pydantic import BaseModel

from app.b2_mail.input import (
    B1Unavailable,
    load_customer_names,
    load_law_customers,
    load_reannounce,
    load_selection,
)
from app.b2_mail.report import section1_unfit, section2_law, section3_tip
from app.core.auto_report import reannounce_pick
from app.core.config import REPO_ROOT
from app.core.period import shown_period
from app.core.schema import Category, Label, SelectedItem, WeeklyReport, WeeklySelection
from app.core.storage import repo

REPORT_JSON = REPO_ROOT / "backend" / "config" / "b2" / "report.json"


class ReportOut(BaseModel):
    report: WeeklyReport
    text: str  # 메일로 나가는 본문만
    review_needed: int
    customer_names: dict[str, str]
    check: str = ""  # 화면 전용 확인 목록 (메일 초안에 넣지 않는다)
    section_order: list[str] = []  # 이번 조립에 쓴 섹션 순서 (빠진 섹션 포함, 화면 상자 순서)
    # 내용이 있는 섹션만 키로 둔다 (값 = 건수). 키가 없으면 내용이 없어 메일에서 빠진 섹션.
    # 이번 주 뺀 섹션(section_dropped)도 내용이 있으면 키가 남는다 (화면: '이번 주 뺌').
    section_counts: dict[str, int] = {}
    section_dropped: list[str] = []  # 담당자가 [이번 주 빼기]로 뺀 섹션 (12/8 미팅, 이 주에만)
    # 내용이 없어도 "해당 없음" 문장으로 남길 섹션 (보고서 자동 생성 탭이 켠 주, KHS 12/10)
    keep_empty: list[str] = []


def config() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(REPORT_JSON.read_text(encoding="utf-8"))
    return data


def section_order(order: list[str] | None, cfg: dict[str, Any] | None = None) -> list[str]:
    """담당자 순서를 다듬는다: 모르는 이름·중복은 빼고, 빠진 섹션은 기본 순서대로 뒤에 붙이고,
    고정 섹션(부적합)은 늘 맨 앞."""
    cfg = cfg or config()
    default: list[str] = list(cfg["section_order_default"])
    first: str = cfg["section_fixed_first"]
    out: list[str] = []
    for sid in [*(order or []), *default]:
        if sid in default and sid not in out and sid != first:
            out.append(sid)
    return [first, *out]


def dropped_sections(dropped: list[str] | None, cfg: dict[str, Any] | None = None) -> list[str]:
    """[이번 주 빼기]로 뺀 섹션을 다듬는다: 모르는 이름·중복·고정 섹션(부적합)은 뺀다."""
    cfg = cfg or config()
    first: str = cfg["section_fixed_first"]
    known: list[str] = list(cfg["section_order_default"])
    return [sid for sid in known if sid in (dropped or []) and sid != first]


def drop(bodies: dict[str, str], dropped: list[str]) -> dict[str, str]:
    """뺀 섹션은 본문을 비운다 → compose()가 통째로 빼고 번호를 다시 매긴다."""
    return {sid: ("" if sid in dropped else body) for sid, body in bodies.items()}


def keep_empty(saved: dict[str, Any], dropped: list[str]) -> list[str]:
    """보고서 자동 생성 탭(KHS)이 켠 주: 내용이 없어도 '해당 없음' 문장으로 남길 섹션.
    담당자가 [이번 주 빼기]로 뺀 섹션은 그대로 뺀다."""
    return [s for s in saved.get("keep_empty_sections") or [] if s not in dropped]


def unfit_suffix(cfg: dict[str, Any], period_end: date) -> dict[str, str]:
    """부적합 섹션 제목 뒤 " (부적합일자 : M/D~M/D)" (담당자용·고객사 메일 공통).

    과거 메일처럼 표기 기간 월~금으로 쓴다 (수집 기간 토~금과 다름, core/period.py).
    """
    start, end = shown_period(period_end)
    return {"unfit": cfg["section1_period"].format(start=_mmdd(start), end=_mmdd(end))}


def compose(
    bodies: dict[str, str],
    order: list[str],
    cfg: dict[str, Any] | None = None,
    suffix: dict[str, str] | None = None,
) -> str:
    """섹션을 순서대로 잇는다. 빈 섹션은 빼고 남은 섹션에 1. 2. 3. 번호를 붙인다.

    suffix: 제목 뒤에 붙일 글 (예: 부적합 제목 뒤 "(부적합일자 : …)").
    """
    cfg = cfg or config()
    names: dict[str, str] = cfg["section_names"]
    keep: list[str] = cfg.get("keep_empty") or []
    empties: dict[str, str] = cfg.get("empty_sections") or {}
    parts: list[str] = []
    for sid in order:
        body = bodies.get(sid, "")
        if not body and sid in keep and empties.get(sid):
            body = f"   {empties[sid]}"  # 보고서 자동 생성: 빈 섹션도 "해당 없음"으로 남긴다
        if body:
            title = f"{len(parts) + 1}. {names[sid]}{(suffix or {}).get(sid, '')}"
            parts.append(f"{title}\n{body}")
    return "\n\n".join(parts)


def _mmdd(d: date) -> str:
    return f"{d.month:02d}/{d.day:02d}"


def _check_text(cfg: dict[str, Any], checks: list[list[str]]) -> str:
    """섹션별 확인 목록을 [1. …] [2. …] [3. …]로 묶은 화면용 글. 없으면 빈 글."""
    parts = [
        "\n".join([f" [{label}]", *lines])
        for label, lines in zip(cfg["check_section_labels"], checks, strict=True)
        if lines
    ]
    return "\n".join(parts)


def _board_law(ws: WeeklySelection) -> list[SelectedItem]:
    """선별 목록에서 '법령 개정'으로 분류된 관련·검토 필요 글 (섹션 1에서는 빠지는 글)."""
    return [
        i
        for i in ws.items
        if section1_unfit.category_of(i) == Category.law_change
        and section1_unfit.label_of(i) in (Label.relevant, Label.review_needed)
    ]


def _bodies(
    report: WeeklyReport,
    names: dict[str, str],
    cfg: dict[str, Any],
    reannounce: str | None,
    who: section2_law.LawWho | None = None,
) -> tuple[dict[str, str], dict[str, int]]:
    """섹션별 본문과, 메일에 들어가는(본문이 있는) 섹션의 건수. 내용이 없는 섹션은 빠진다."""
    items = report.section1_items
    bodies = {
        "unfit": section1_unfit.render_unfit(items, names, cfg["empty_section1"]),
        "inspection": section1_unfit.render_inspection(items, names),
        "law": section2_law.render(report.section2_items, reannounce, who),
        "tip": section3_tip.render(report.section3_tip),
    }
    counts = {
        "unfit": len(section1_unfit.body_unfit(items)),
        "inspection": len(section1_unfit.body_inspection(items)),
        "law": len(report.section2_items) + (1 if reannounce else 0),
        "tip": 1,
    }
    return bodies, {sid: n for sid, n in counts.items() if bodies.get(sid)}


def section_counts(run_id: int, token: str | None, source: str = "api") -> dict[str, int]:
    """[보고서 조립] 전에도 섹션마다 메일에 들어가는지(건수)를 본다 (12/4 KHW).

    보고서는 저장하지 않는다.

    조립하면 B2-08 '확정'이 풀리므로, 화면을 열 때는 이 함수로 건수만 센다.
    """
    ws = load_selection(run_id, token, source)
    names = load_customer_names(token, source)
    saved = repo.get_report(run_id) or {}
    report = WeeklyReport(
        run_id=run_id,
        period_start=ws.period_start,
        period_end=ws.period_end,
        week_label=ws.week_label,
        section1_items=section1_unfit.pick(ws.items),
        section2_items=section2_law.order_new(ws.law_changes),
        section3_tip=saved.get("tip"),
    )
    return _bodies(report, names, config(), saved.get("reannounce"))[1]


def _allowed_heads(
    run_id: int, token: str | None, source: str, reannounce: str | None
) -> set[str] | None:
    """재안내 글에 법령 글이 있으면, 지금 재안내가 허용된 법령 글 첫 줄들 (b1 #96).

    b1을 못 읽으면 None: 확인 목록에 '허용 취소' 줄을 넣지 않을 뿐, 보고서 조립은 막지 않는다.
    """
    if not reannounce or not section2_law.law_heads(reannounce):
        return None
    try:
        rows = load_reannounce(run_id, token, source)
    except B1Unavailable:
        return None
    return {section2_law.reannounce_option(r).text.splitlines()[0] for r in rows}


def _law_who(
    run_id: int, token: str | None, source: str, names: dict[str, str], reannounce: str | None
) -> section2_law.LawWho | None:
    """담당자용 요약 법령마다 '관련화주' 줄에 쓸 자료 (SAMC 12/10).

    b1을 못 읽거나 샘플이면 None (줄을 붙이지 않음)."""
    try:
        law_customers = load_law_customers(run_id, token, source)
        if law_customers is None:
            return None
        rows = load_reannounce(run_id, token, source) if reannounce else []
    except B1Unavailable:
        return None
    ids = {
        str(r["law_name"]): str(r["law_id"]) for r in rows if r.get("law_name") and r.get("law_id")
    }
    # 보고서 자동 생성이 만든 재안내면 고객사마다 AI가 고른 법령만 남긴다 (KHS, 12/11 HS)
    law_customers = reannounce_pick.narrow(
        repo.get_report(run_id) or {}, law_customers, {v: k for k, v in ids.items()}
    )
    return section2_law.LawWho(law_customers=law_customers, names=names, reannounce_ids=ids)


def build(run_id: int, token: str | None, source: str = "api") -> tuple[ReportOut, WeeklySelection]:
    ws = load_selection(run_id, token, source)
    names = load_customer_names(token, source)
    saved = repo.get_report(run_id) or {}
    tip = saved.get("tip")
    reannounce = saved.get("reannounce")
    # B2-08 보관 기록은 남기되, 다시 조립하면 내용이 바뀔 수 있어 '확정'은 푼다(다시 보관하면 확정).
    archive = saved.get("archive")
    if archive:
        archive = {**archive, "confirmed": False}
    cfg = config()
    report = WeeklyReport(
        run_id=run_id,
        period_start=ws.period_start,
        period_end=ws.period_end,
        week_label=ws.week_label,
        section1_items=section1_unfit.pick(ws.items),
        section2_items=section2_law.order_new(ws.law_changes),
        section3_tip=tip,
    )
    review = sum(1 for i in ws.items if section1_unfit.label_of(i) == Label.review_needed)
    period = (ws.period_start, ws.period_end)
    order = section_order(saved.get("section_order"), cfg)
    dropped = dropped_sections(saved.get("section_dropped"), cfg)
    items = report.section1_items
    bodies, present = _bodies(
        report, names, cfg, reannounce, _law_who(run_id, token, source, names, reannounce)
    )
    suffix = unfit_suffix(cfg, ws.period_end)
    # 이번 주 뺀 섹션은 확인 목록도 숨긴다 (예: 법령을 뺐으면 '재안내 글을 써 주세요'가 안 뜨게)
    check_items, check_review = items, section1_unfit.pick_review(ws.items)
    if "inspection" in dropped:  # 검사지시를 뺐으면 그 줄도 숨긴다
        insp = section1_unfit.INSPECTION
        check_items = [i for i in items if section1_unfit.category_of(i) not in insp]
        check_review = [i for i in check_review if section1_unfit.category_of(i) not in insp]
    checks = [
        section1_unfit.check_lines(check_items, names, check_review),
        []
        if "law" in dropped
        else section2_law.check_lines(
            report.section2_items,
            period,
            reannounce,
            _board_law(ws),
            names,
            _allowed_heads(run_id, token, source, reannounce),
        ),
        [] if "tip" in dropped else section3_tip.check_lines(tip),
    ]
    keep = keep_empty(saved, dropped)
    text = compose(drop(bodies, dropped), order, {**cfg, "keep_empty": keep}, suffix)
    check = _check_text(cfg, checks)
    repo.save_report(
        run_id,
        {
            **report.model_dump(mode="json"),
            "tip": tip,
            **({"tip_topic": saved["tip_topic"]} if saved.get("tip_topic") else {}),
            "reannounce": reannounce,
            **({"section_order": saved["section_order"]} if saved.get("section_order") else {}),
            **({"section_dropped": dropped} if dropped else {}),
            **(
                {"keep_empty_sections": saved["keep_empty_sections"]}
                if saved.get("keep_empty_sections")
                else {}
            ),
            "text": text,
            "check": check,
            **({"archive": archive} if archive else {}),
        },
    )
    out = ReportOut(
        report=report,
        text=text,
        review_needed=review,
        customer_names=names,
        check=check,
        section_order=order,
        section_counts=present,
        section_dropped=dropped,
        keep_empty=keep,
    )
    return out, ws


def _unconfirm(saved: dict[str, Any]) -> None:
    """보고서 내용이 바뀌면 B2-08 '확정'을 푼다 (save_report도 상태를 draft로 저장한다)."""
    if saved.get("archive"):
        saved["archive"] = {**saved["archive"], "confirmed": False}


def set_tip(run_id: int, tip: str | None, topic_id: str | None = None) -> None:
    """팁 글과, 그 글을 만든 주제(화면 주제 목록에 '보고서에 들어감' 표시용, 12/4 KHW)."""
    saved = repo.get_report(run_id) or {}
    saved["tip"] = tip or None
    saved["tip_topic"] = (topic_id or None) if tip else None
    _unconfirm(saved)
    repo.save_report(run_id, saved)


def get_reannounce(run_id: int) -> str | None:
    """저장해 둔 재안내 글 (화면이 다시 열려도 글상자에 채우려고 읽는다)."""
    text = (repo.get_report(run_id) or {}).get("reannounce")
    # 12/8 전에 저장한 글도 글상자에는 새 모양(# 제목 링크)으로 보여 준다
    return section2_law.link_heads(str(text)) if text else None


def get_section_order(run_id: int) -> list[str]:
    """저장해 둔 섹션 순서 (없으면 기본 순서). 화면 상자 순서."""
    return section_order((repo.get_report(run_id) or {}).get("section_order"))


def is_built(run_id: int) -> bool:
    """이 주에 [보고서 조립]을 한 번이라도 했는지 (조립하면 본문 text가 저장된다)."""
    return bool((repo.get_report(run_id) or {}).get("text"))


def get_section_dropped(run_id: int) -> list[str]:
    """이 주에 [이번 주 빼기]로 뺀 섹션 (없으면 빈 목록)."""
    return dropped_sections((repo.get_report(run_id) or {}).get("section_dropped"))


def set_section_order(
    run_id: int, order: list[str], dropped: list[str] | None = None
) -> tuple[list[str], list[str]]:
    """담당자가 끌어서 바꾼 섹션 순서와 이번 주 뺀 섹션을 저장한다 (부적합은 늘 맨 앞, 뺄 수 없음).

    dropped가 None이면(예전 화면) 뺀 섹션은 그대로 둔다. 다시 조립하면 반영.
    """
    clean = section_order(order)
    saved = repo.get_report(run_id) or {}
    saved["section_order"] = clean
    if dropped is not None:
        saved["section_dropped"] = dropped_sections(dropped)
    _unconfirm(saved)
    repo.save_report(run_id, saved)
    return clean, dropped_sections(saved.get("section_dropped"))


def set_reannounce(run_id: int, text: str | None) -> None:
    """새 개정이 없는 주에 섹션 2에 넣을 재안내 글 (담당자가 근거와 함께 직접 쓴다)."""
    saved = repo.get_report(run_id) or {}
    saved["reannounce"] = text or None
    _unconfirm(saved)
    repo.save_report(run_id, saved)
