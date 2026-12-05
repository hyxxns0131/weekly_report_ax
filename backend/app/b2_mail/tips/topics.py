"""B2-07 오늘의 팁 주제 후보.

- 고정 주제: 제안서 6번 예시 4개 + 과거 메일 팁 주제 6개 (config/b2/tips.json "fixed", 12/5).
- 이번 주 주제: b1 결과(공개 원문)의 부적합 식품유형 빈도·통관단계 검사지시에서 만든다.
  고객사 판단 결과(matches)는 쓰지 않는다 → AI로 보내도 고객사 정보가 나가지 않는다.
- 근거 줄(basis)은 설정·원문 값만 쓴다. AI가 만들지 않는다.
"""

import json
from collections import Counter
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.b2_mail.report.section1_unfit import category_of, label_of
from app.core.config import REPO_ROOT
from app.core.schema import Category, Label, SelectedItem, WeeklySelection

TIPS_JSON = REPO_ROOT / "backend" / "config" / "b2" / "tips.json"


class Topic(BaseModel):
    id: str
    title: str
    kind: Literal["fixed", "week"]
    guide: str  # 무엇을 안내할지 (AI·담당자용 설명)
    basis: list[str]  # 근거·출처 줄 + 링크 (그대로 팁 끝에 붙는다)
    facts: list[str] = Field(default_factory=list)  # 이번 주 원문에서 가져온 사실 (숫자는 여기서만)


def config() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(TIPS_JSON.read_text(encoding="utf-8"))
    return data


def fixed_topics() -> list[Topic]:
    return [
        Topic(id=t["id"], title=t["title"], kind="fixed", guide=t["guide"], basis=t["basis"])
        for t in config()["fixed"]
    ]


def _in_report(item: SelectedItem) -> bool:
    return label_of(item) in (Label.relevant, Label.review_needed)


def _food_type(item: SelectedItem) -> str | None:
    e = item.extracted
    return (e.food_type_std or e.food_type_raw) if e else None


def _unique_links(urls: list[str | None], source_line: str) -> list[str]:
    """근거 링크: 같은 주소는 한 번만, 출처 줄에 이미 있는 주소(목록 화면 등)는 뺀다.

    정보마루 화면 읽기는 항목마다 같은 목록 주소를 원문 링크로 넣을 수 있어서,
    그대로 붙이면 같은 링크가 항목 수만큼 반복된다.
    """
    out: list[str] = []
    for url in urls:
        if url and url not in out and url not in source_line:
            out.append(url)
    return out


def week_topics(ws: WeeklySelection) -> list[Topic]:
    w = config()["week"]
    unknown = w["unknown"]
    out: list[Topic] = []

    unfit = [i for i in ws.items if category_of(i) == Category.unfit and _in_report(i)]
    counts = Counter(ft for i in unfit if (ft := _food_type(i)))
    for n, (food_type, count) in enumerate(counts.most_common(int(w["unfit_top"])), start=1):
        rows = [i for i in unfit if _food_type(i) == food_type]
        facts = [w["unfit_fact"].format(count=count, food_type=food_type)]
        for i in rows:
            e = i.extracted
            facts.append(
                w["unfit_item_fact"].format(
                    posted_at=i.raw.posted_at.isoformat() if i.raw.posted_at else unknown,
                    country=(e.origin_country if e else None) or unknown,
                    violation=(e.violation if e else None) or unknown,
                )
            )
        links = _unique_links([i.raw.url for i in rows], w["source_unfit"])
        out.append(
            Topic(
                id=f"week_unfit_{n}",
                title=w["unfit_title"].format(food_type=food_type, count=count),
                kind="week",
                guide=w["unfit_guide"],
                basis=[w["source_unfit"], *links],
                facts=facts,
            )
        )

    orders = [i for i in ws.items if category_of(i) == Category.inspection_order and _in_report(i)]
    for n, i in enumerate(orders, start=1):
        e = i.extracted
        start = e.period_start.isoformat() if e and e.period_start else unknown
        end = e.period_end.isoformat() if e and e.period_end else unknown
        fact = w["inspection_fact"].format(
            food_type=_food_type(i) or unknown,
            country=(e.origin_country if e else None) or unknown,
            start=start,
            end=end,
        )
        out.append(
            Topic(
                id=f"week_inspection_{n}",
                title=w["inspection_title"].format(title=i.raw.title),
                kind="week",
                guide=w["inspection_guide"],
                basis=[w["source_inspection"], *_unique_links([i.raw.url], w["source_inspection"])],
                facts=[fact],
            )
        )
    return out
