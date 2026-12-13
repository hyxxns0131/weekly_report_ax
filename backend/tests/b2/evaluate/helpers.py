"""B2-06 테스트용 가상 항목·정답 만들기 (가상 A사·B사·C사 = C001~C003)."""

from datetime import date
from typing import Any

from app.b2_mail.evaluate.golden import Golden, GoldenItem
from app.core.schema import SelectedItem, WeeklySelection


def item(
    key: str,
    *,
    title: str = "",
    label: str = "relevant",
    category: str = "unfit",
    product: str | None = None,
    maker: str | None = None,
    country: str | None = None,
    food_type: str | None = None,
    matches: list[tuple[str, str]] | None = None,  # (고객사 ID, 규칙)
) -> SelectedItem:
    data: dict[str, Any] = {
        "raw": {
            "id": f"manual:{key}",
            "run_id": 1,
            "source": "manual",
            "title": title or f"[가상] {product or key}",
            "body": "",
            "posted_at": "2026-11-17",
            "url": None,
            "collected_at": "2026-11-20T17:00:00+09:00",
        },
        "selection": {
            "item_id": f"manual:{key}",
            "ai_label": label,
            "ai_category": category,
            "ai_reason": "가상",
            "evidence_quote": "",
        },
        "extracted": {
            "item_id": f"manual:{key}",
            "product_name_ko": product,
            "maker": maker,
            "origin_country": country,
            "food_type_raw": food_type,
        },
        "matches": [
            {
                "item_id": f"manual:{key}",
                "customer_id": cid,
                "ai_matched": True,
                "rule": rule,
                "confidence": "high",
                "reason": "가상",
            }
            for cid, rule in (matches or [])
        ],
    }
    return SelectedItem.model_validate(data)


def week(items: list[SelectedItem]) -> WeeklySelection:
    return WeeklySelection(
        run_id=1,
        period_start=date(2026, 11, 16),
        period_end=date(2026, 11, 22),
        week_label="2026년 11월 4주차",  # 11/16 주 = 보내는 월요일 11/23 기준 (12/5 규칙)
        items=items,
    )


def gold(*items: GoldenItem) -> Golden:
    return Golden(
        id="test-week",
        week_label="2026년 11월 4주차",
        period_start=date(2026, 11, 16),
        period_end=date(2026, 11, 22),
        virtual=True,
        items=list(items),
    )


def g(ref: str, product: str, **kw: Any) -> GoldenItem:
    return GoldenItem(ref=ref, product=product, **kw)
