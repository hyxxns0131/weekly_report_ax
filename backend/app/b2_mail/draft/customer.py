"""B2-03 고객사별 안내 메일 초안 (DESIGN.md 10-2). 그 고객사 관련 항목만 넣는다.

- 본문에는 담당자 메일과 같은 기준으로 '확정된' 판단만 넣는다
  (담당자 [유지], 또는 확인 전이라도 신뢰도 높음 = section1_unfit.confirmed_ids).
- 담당자 메일과 같이 부적합·통관단계 검사지시만 다룬다 (section1_unfit.mail_items).
  그 밖의 관련 소식만 있는 고객사에는 메일을 만들지 않는다.
- 확인 전 후보(신뢰도 중간)는 본문에 넣지 않고 warnings()로 초안 경고에만 남긴다.
  확인 전 후보만 있는 고객사에는 메일을 만들지 않는다 (pending_only).
- 예전에 만든 초안의 고객사가 다시 만들 때 대상에서 빠지면, 초안은 지우지 않고
  [대상 제외] 경고를 붙이고 승인을 푼다. 이 경고가 있으면 승인할 수 없다.
  다시 대상이 되면 초안을 다시 만들 때 경고가 사라진다.
- 법령 섹션은 LSH 법령 카드에서 이 고객사를 고른 법령만 넣는다 (b1 /law/customers, 12/7).
  재안내 글도 법령 덩어리마다 같은 기준으로 거른다. 정보가 없으면(샘플) 담당자 메일과 같다.
- 검역 정보(오늘의 팁) 섹션은 담당자 메일과 같다.
- 섹션 순서·빈 섹션 빼기·번호는 담당자 메일과 같은 규칙(report/service.compose).
  그 고객사에 부적합이 없으면 부적합 섹션도 뺀다.
- 머리말·맺음말 문구는 config/b2/mail.json의 customer_body에서만 고친다.
"""

from typing import Any

from app.b2_mail.report import section1_unfit, section2_law, section3_tip
from app.b2_mail.report.service import (
    ReportOut,
    compose,
    config,
    drop,
    section_order,
    unfit_suffix,
)
from app.core.schema import MailDraft, SelectedItem


def related_items(out: ReportOut, customer_id: str) -> list[SelectedItem]:
    """본문에 넣을 항목: 그 고객사와의 판단이 확정된 것만."""
    return [
        i
        for i in section1_unfit.mail_items(out.report.section1_items)
        if customer_id in section1_unfit.confirmed_ids(i)
    ]


def pending_items(out: ReportOut, customer_id: str) -> list[SelectedItem]:
    """확인 전 후보: 관련으로 나왔지만 아직 확정되지 않은 항목 (본문에 넣지 않음)."""
    return [
        i
        for i in section1_unfit.mail_items(out.report.section1_items)
        if customer_id in section1_unfit.matched_ids(i)
        and customer_id not in section1_unfit.confirmed_ids(i)
    ]


def recipients(out: ReportOut) -> list[str]:
    """안내 메일을 만들 고객사: 확정된 관련 항목이 1건 이상인 곳."""
    return sorted(
        {
            cid
            for i in section1_unfit.mail_items(out.report.section1_items)
            for cid in section1_unfit.confirmed_ids(i)
        }
    )


def pending_only(out: ReportOut) -> list[str]:
    """확인 전 후보만 있어 메일을 만들지 않은 고객사."""
    candidates = {
        cid
        for i in section1_unfit.mail_items(out.report.section1_items)
        for cid in section1_unfit.matched_ids(i)
    }
    return sorted(candidates - set(recipients(out)))


def body(
    out: ReportOut,
    customer_id: str,
    cfg: dict[str, Any] | None = None,
    reannounce: str | None = None,
    law_customers: dict[str, list[str]] | None = None,
    reannounce_ids: dict[str, str] | None = None,
) -> str:
    if cfg is None:
        from app.b2_mail.draft.service import mail_config  # service가 이 파일을 import한다

        cfg = mail_config()
    rcfg = config()
    m = cfg["customer_body"]
    items = related_items(out, customer_id)
    # 법령은 LSH 법령 카드에서 이 고객사를 고른 것만 (b1 /law/customers, 12/7)
    laws, again = section2_law.for_customer(
        out.report.section2_items, reannounce, customer_id, law_customers, reannounce_ids
    )
    bodies = {
        "unfit": section1_unfit.render_unfit(
            items, {}, "", show_customers=False, customer_id=customer_id
        ),
        "inspection": section1_unfit.render_inspection(items, {}, show_customers=False),
        "law": section2_law.render(laws, again),
        # 팁은 모든 고객사에 같이 가는 글: 고객사 이름은 '해당 화주'로 (담당자용은 실제 이름, 12/10)
        "tip": section3_tip.render(
            section3_tip.hide_customers(out.report.section3_tip, out.customer_names)[0]
        ),
    }
    # [이번 주 빼기]로 뺀 섹션은 담당자용처럼 고객사 메일에서도 뺀다 (12/8 미팅)
    bodies = drop(bodies, out.section_dropped)
    if not bodies["unfit"] and not bodies["inspection"]:  # 대상이 아닌 고객사 (보통 없음)
        # 검사지시 섹션을 이번 주 뺐으면 문장에서도 '검사지시'를 뺀다 (12/9)
        key = "inspection" in out.section_dropped and "empty_section1_customer_unfit"
        bodies["unfit"] = f"  {rcfg[key or 'empty_section1_customer']}"
    order = out.section_order or section_order(None, rcfg)
    # 부적합 기간도 담당자용처럼 제목 뒤에 붙인다: 어느 주 자료인지 고객사도 알 수 있게 (12/5)
    period = unfit_suffix(rcfg, out.report.period_end)
    keep = [s for s in out.keep_empty if s not in out.section_dropped]  # 보고서 자동 생성 (12/10)
    sections = compose(bodies, order, {**rcfg, "keep_empty": keep}, period)
    # 인사·맺음말·끝 안내 문장은 넣지 않는다 (Gmail 명함이 붙인다, 과거 메일에 없음)
    return "\n\n".join([m["intro"], sections])


DROPPED_MARK = "[대상 제외]"  # 이 표시가 붙은 초안은 승인할 수 없다 (send/approve.py)


def dropped_warning(cfg: dict[str, Any]) -> str:
    return f"{DROPPED_MARK} {cfg['customer_warnings']['dropped']}"


def is_dropped(d: MailDraft) -> bool:
    """예전에 만들었지만 다시 만들 때 안내 대상에서 빠진 고객사 초안."""
    return any(w.startswith(DROPPED_MARK) for w in d.warnings)


def warnings(out: ReportOut, customer_id: str, cfg: dict[str, Any]) -> list[str]:
    w = cfg["customer_warnings"]
    found: list[str] = []
    count = len(pending_items(out, customer_id))
    if count:
        found.append(w["pending_items"].format(count=count))
    tip = out.report.section3_tip
    if section3_tip.render(tip) and section3_tip.hide_customers(tip, out.customer_names)[1]:
        found.append(w["tip_names_hidden"])
    return found
