"""B1-13 기간 밖 법령 재안내 허용 (12-04 사용자 결정).

- 보고 기간 밖 법령은 메일로 가지 않는다(result.py). 담당자가 이번 주 항목 확인하기의 법령 카드에서
  [재안내 허용하기]를 누른 것만 메일 탭(b2) 재안내 칸의 고르기 목록에 나온다.
- 허용 표시는 data/b1_reannounce.json(커밋 안 함)에 {회차: [법령 id]}로 둔다.
  LawChange에 칸을 더하지 않으려고 따로 둔다 (core/schema.py는 KHS 고정).
- 붙여 넣을 글은 메일 탭 재안내 칸 예시와 같은 모양. 법령명·번호·날짜·조항·출처는 저장된 원문 값만,
  없으면 "확인 필요" (AGENTS.md 0-6).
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


class ReannounceItem(BaseModel):
    law_id: str
    title: str  # 고르기 목록에 보이는 이름: 「법령명」 개정 구분 (시행 날짜)
    effective_at: date | None
    source_url: str | None
    text: str  # 재안내 칸에 넣을 글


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
            effective_at=law.effective_at,
            source_url=law.source_url,
            text=text(run_id, law),
        )
        for law in repo.list_law(run_id)
        if law.id in on and out_of_period(run_id, law)
    ]
