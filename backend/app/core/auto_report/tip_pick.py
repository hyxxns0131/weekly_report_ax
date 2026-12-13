"""오늘의 팁 랜덤 고르기 (보고서 자동 생성, 12-10 사용자 요청).

- 고정 주제(config/b2/tips.json "fixed") 중 하나를 무작위로 고른다.
- 최근 RECENT_WEEKS주(이 주 앞 주차들)에 쓴 주제는 뺀다. 다 썼으면 가장 오래전에 쓴 주제.
- 글은 기존 팁 초안(b2_mail/tips/writer.ai_draft)을 그대로 쓴다. 근거 줄은 설정 값 그대로.
"""

import random
from datetime import date

from app.b2_mail.tips.topics import Topic, fixed_topics
from app.core.storage import local_db, repo

RECENT_WEEKS = 4


def _end(run: local_db.RunRow) -> date:
    return date.fromisoformat(run.period_end[:10])


def used_topics(run_id: int) -> list[str]:
    """이 주 앞 주차들에 보고서에 넣은 팁 주제, 가까운 주가 먼저."""
    run = local_db.get_run(run_id)
    if run is None:
        return []
    reports = repo.list_reports()
    before = sorted(
        (r for r in local_db.list_runs() if _end(r) < _end(run)), key=_end, reverse=True
    )
    out: list[str] = []
    for r in before:
        topic = (reports.get(r.id) or {}).get("tip_topic")
        if topic and reports[r.id].get("tip"):
            out.append(str(topic))
    return out


def pick(run_id: int, rng: random.Random | None = None) -> Topic | None:
    topics = fixed_topics()
    if not topics:
        return None
    rng = rng or random.Random()
    used = used_topics(run_id)
    recent = set(used[:RECENT_WEEKS])
    fresh = [t for t in topics if t.id not in recent]
    if fresh:
        return rng.choice(fresh)
    # 모두 최근에 썼다: 가장 오래전에 쓴 주제 (목록에서 가장 늦게 나오는 것)
    order = {tid: i for i, tid in enumerate(used[:RECENT_WEEKS])}
    return max(topics, key=lambda t: order.get(t.id, -1))
