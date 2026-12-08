"""B1-13 기간 밖 법령 재안내 허용 (12-04 사용자 결정).

- 보고 기간 밖 법령은 메일로 가지 않는다(result.py). 담당자가 이번 주 항목 확인하기의 법령 카드에서
  [재안내 허용하기]를 누른 것만 메일 탭(b2) 재안내 칸의 고르기 목록에 나온다.
- 허용 표시는 data/b1_reannounce.json(커밋 안 함)에 {회차: [법령 id]}로 둔다.
  LawChange에 칸을 더하지 않으려고 따로 둔다 (core/schema.py는 KHS 고정).
- 붙여 넣을 글은 메일 탭 재안내 칸 예시와 같은 모양. 법령명·번호·날짜·조항·출처는 저장된 원문 값만,
  없으면 "확인 필요" (AGENTS.md 0-6). 조문 원문(공포문 포함)도 정보로 그대로 넘기고, 메일에 어떻게
  넣을지는 메일 탭(b2)이 정한다 (12-04 사용자 결정).
- 요지: 이 회차에서 확인한 글 → 같은 법령을 예전 회차에서 확인한 글 → AI 발췌 순으로 쓴다.
  재안내 법령은 보통 지난주에 확인했고, 이번 주 회차에는 확인 기록이 비어 있어서다.
"""

import json
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from app.b1_select.law.summarize import tidy_excerpt
from app.b1_select.result import clean_articles, in_period
from app.core.config import get_settings
from app.core.schema import LawChange
from app.core.storage import local_db, repo

MISSING = "확인 필요"


def _target(law_id: str) -> dict[str, str | None]:
    from app.b1_select.law import targets  # 순환 import 피하기

    t = targets.get(law_id)
    products = None if t.unclear or not t.products else t.products
    return {"target_products": products, "conditions": t.conditions or None}


class ReannounceItem(BaseModel):
    """칸 값은 원문 값 그대로(없으면 None), text는 그 값으로 만든 완성 글.
    메일 탭이 자기 양식(고정 문장 → 1. 대상 제품 → 2. 조건 → # 요약 → 출처)으로 다시 쓸 수 있게
    칸 값을 같이 내려 준다 (12-04 KHW 요청)."""

    law_id: str
    title: str  # 고르기 목록에 보이는 이름: 「법령명」 개정 구분 (시행 날짜)
    law_name: str | None
    change_type: str | None
    number: str | None
    promulgated_at: date | None
    effective_at: date | None
    articles: str | None  # 조문 원문 (HTML 태그·법제처 화면 안내문만 지움, 공포문은 그대로)
    summary: str | None  # 담당자가 확인한 요지 (이 회차 → 예전 회차). 확인한 적 없으면 None
    ai_summary: str | None  # 확인한 요지가 없을 때 text에 대신 쓴 AI 발췌
    source_url: str | None
    text: str  # 재안내 칸에 넣을 글
    # 대상 제품·조건 (12-09, law/targets.py): 담당자 수정본 → AI 초안. 확인 필요면 None
    target_products: str | None = None
    conditions: str | None = None


def _file() -> Path:
    return get_settings().data_dir / "b1_reannounce.json"


def _load() -> dict[str, list[str]]:
    try:
        raw = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): [str(x) for x in v] for k, v in raw.items() if isinstance(v, list)}


def allowed_ids(run_id: int) -> list[str]:
    return _load().get(str(run_id), [])


def set_allowed(run_id: int, law_id: str, on: bool) -> list[str]:
    data = _load()
    ids = [x for x in data.get(str(run_id), []) if x != law_id]
    if on:
        ids.append(law_id)
    data[str(run_id)] = ids
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return ids


def out_of_period(run_id: int, law: LawChange) -> bool:
    run = local_db.get_run(run_id)
    return run is not None and not in_period(law, run.period_start, run.period_end)


def confirmed_summary(run_id: int, law: LawChange) -> str | None:
    """이 회차 → 예전 회차 순으로 담당자가 확인한 요지."""
    if law.final_summary and law.final_summary.strip():
        return law.final_summary.strip()
    for rid in range(run_id - 1, 0, -1):
        for old in repo.list_law(rid):
            if old.id == law.id and old.final_summary and old.final_summary.strip():
                return old.final_summary.strip()
    return None


def _v(x: object) -> str:
    s = str(x).strip() if x is not None else ""
    return s or MISSING


def title(law: LawChange) -> str:
    kind = f" {law.change_type}" if law.change_type else ""
    return f"「{_v(law.law_name)}」{kind} (시행 {_v(law.effective_at)})"


def text(run_id: int, law: LawChange) -> str:
    kind = f" {law.change_type}" if law.change_type else ""
    summary = confirmed_summary(run_id, law) or tidy_excerpt(law.ai_summary)
    return "\n".join(
        [
            f"이전에 안내드린 「{_v(law.law_name)}」{kind}({_v(law.number)}, "
            f"공포·고시 {_v(law.promulgated_at)}, 시행 {_v(law.effective_at)})의 "
            "개정 사항을 다시 안내드립니다.",
            f"주요 개정 조항: {_v(clean_articles(law.articles))}",
            f"# 요약 : {_v(summary)}",
            f"출처: {_v(law.source_url)}",
        ]
    )


def items(run_id: int) -> list[ReannounceItem]:
    """메일 탭 고르기 목록: 이 회차에서 허용했고 지금도 기간 밖인 법령."""
    on = set(allowed_ids(run_id))
    return [
        ReannounceItem(
            law_id=law.id,
            title=title(law),
            law_name=law.law_name,
            change_type=law.change_type,
            number=law.number,
            promulgated_at=law.promulgated_at,
            effective_at=law.effective_at,
            articles=clean_articles(law.articles),
            summary=confirmed_summary(run_id, law),
            ai_summary=tidy_excerpt(law.ai_summary),
            source_url=law.source_url,
            text=text(run_id, law),
            **_target(law.id),
        )
        for law in repo.list_law(run_id)
        if law.id in on and out_of_period(run_id, law)
    ]
