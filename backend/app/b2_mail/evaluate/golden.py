"""B2-06 과거 보고서 정답 읽기: samples/past_reports/*.json (비식별, KHW).

정답 1건 = 실제로 보낸 주간 메일 1통. 섹션 1 표의 한 줄이 정답 항목 하나다.
- 정답은 보고 기간 날짜(period_start~end)로 찾는다. 주차 이름은 12/5부터 과거 메일과 같은
  규칙(core/period.py)이지만, 사람이 적은 표기라 날짜가 더 확실하다.
- 고객사는 가명 ID(C001 등)만 둔다. 실명은 쓰지 않는다.
- common=true: "농산물 수입 화주 전체"처럼 모든 고객사 공통 안내. 고객사 채점에서 뺀다.
- 실제 정답(Supabase 비공개 표 past_report·past_report_match)은 PM만 읽을 수 있어
  지금은 이 폴더의 파일만 읽는다. SAMC 자료를 받으면 같은 형식으로 내보내 넣는다.
"""

import json
from datetime import date
from pathlib import Path

from pydantic import BaseModel, Field

from app.core.config import REPO_ROOT
from app.core.schema import Category

PAST = REPO_ROOT / "samples" / "past_reports"


class GoldenItem(BaseModel):
    ref: str
    category: Category = Category.unfit
    country: str | None = None
    maker: str | None = None
    product: str
    food_type: str | None = None
    common: bool = False
    customers: list[str] = Field(default_factory=list)


class Golden(BaseModel):
    id: str
    week_label: str
    period_start: date
    period_end: date
    virtual: bool = False
    items: list[GoldenItem]


class GoldenInfo(BaseModel):
    """화면 목록용 요약."""

    id: str
    week_label: str
    period_start: date
    period_end: date
    virtual: bool
    item_count: int


def _all() -> list[Golden]:
    return [_load(p) for p in sorted(Path(PAST).glob("*.json"))]


def _load(path: Path) -> Golden:
    return Golden.model_validate(json.loads(path.read_text(encoding="utf-8")))


def list_info() -> list[GoldenInfo]:
    return [
        GoldenInfo(
            id=g.id,
            week_label=g.week_label,
            period_start=g.period_start,
            period_end=g.period_end,
            virtual=g.virtual,
            item_count=len(g.items),
        )
        for g in _all()
    ]


def find(golden_id: str) -> Golden | None:
    return next((g for g in _all() if g.id == golden_id), None)
