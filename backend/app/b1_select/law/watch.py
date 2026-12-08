"""B1-12 한 번 본 법령 기록 (12-08 사용자 결정: 공포와 시행이 1~2년 떨어져도 확실히 재안내).

법제처 고시 검색은 발령일 범위로만 받으므로(law_api.search_admrul_issued) 공포가 오래전인 개정은
검색 범위를 벗어날 수 있다. 그래서 법령 수집 때 고른 법령을 data/b1_law_watch.json에
{법령 id: LawChange} 그대로 적어 두고, 시행일이 다가오면(new_in_force.is_upcoming)
이 기록에서도 꺼낸다.
- 공개 법령 정보만 둔다(고객사 정보 없음). 이 PC 파일이며 커밋하지 않는다(data/는 .gitignore).
- 담당자가 고친 요지(final_summary)는 회차 기록(law_change_work)에 있으므로
  여기 값은 원문 값으로만 쓴다.
- 식약처 공지는 시행일이 없어 기록하지 않는다.
"""

import json
from datetime import date
from pathlib import Path

from app.b1_select.law import new_in_force, notices
from app.core.config import get_settings
from app.core.schema import LawChange


def _file() -> Path:
    return get_settings().data_dir / "b1_law_watch.json"


def _load() -> dict[str, LawChange]:
    try:
        raw = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out: dict[str, LawChange] = {}
    for k, v in raw.items() if isinstance(raw, dict) else []:
        try:
            out[str(k)] = LawChange.model_validate(v)
        except ValueError:
            continue
    return out


def remember(changes: list[LawChange]) -> None:
    """시행일이 있는 법령을 기록한다. 같은 id는 새 값으로 바꾼다(시행일 정정 반영)."""
    keep = [c for c in changes if c.effective_at and not notices.is_notice(c)]
    if not keep:
        return
    data = _load()
    for c in keep:
        data[c.id] = c.model_copy(update={"final_summary": None})
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    body = {k: v.model_dump(mode="json") for k, v in data.items()}
    f.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")


def upcoming(start: date, end: date, skip: set[str]) -> list[LawChange]:
    """기록 중 이번 회차에 곧 시행되는 법령 (skip = 이미 찾은 id)."""
    return [
        c for c in _load().values() if c.id not in skip and new_in_force.is_upcoming(c, start, end)
    ]
