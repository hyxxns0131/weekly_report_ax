"""B2-07 '지난 팁 불러오기' 목록 (12/10 KHW 인수인계 ④, 법령 재안내 칸과 같은 모양).

- 프로그램에서 저장한 지난 팁 글(report/past.py) + 과거 메일 10통의 팁 글(config/b2/past_tips.json).
- 묶음: 분야 → 주제 순(tips.json·추가 주제 순서). 지금은 없는 주제로 쓴 글은 '예전 주제',
  주제 없이 직접 쓴 글·올린 자료 AI 요약은 맨 아래 '직접 쓴 글'.
- 같은 글은 가장 최근 한 줄만(몇 주에 썼는지 센다). 과거 메일 글과 같은 글을 프로그램에서 다시
  쓰면 프로그램 쪽 한 줄로 합친다.
- 같은 주제 안에서는 최신 글이 위, 나머지는 "예전 글"(older).
- 그 주제의 '기준 바뀐 날짜'보다 먼저 쓴 글에는 경고(basis_changed). 숨기지 않는다 (결정 5).
"""

import json
from datetime import date
from typing import Any

from app.b2_mail.report.past import PastText, past_texts
from app.b2_mail.tips.topics import Topic, categories, config, fixed_topics
from app.core.config import REPO_ROOT

PAST_TIPS_JSON = REPO_ROOT / "backend" / "config" / "b2" / "past_tips.json"
OTHER_GROUP = "예전 주제"
OWN_GROUP = "직접 쓴 글"


def _seed_rows() -> list[dict[str, Any]]:
    if not PAST_TIPS_JSON.exists():
        return []
    data: dict[str, Any] = json.loads(PAST_TIPS_JSON.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = data.get("items", [])
    return rows


def _short_week(label: str) -> str:
    return label.split("년", 1)[-1].strip() if "년" in label else label


def seed_texts(topics: list[Topic]) -> list[PastText]:
    """과거 메일 팁 글 → PastText. 최신 메일이 먼저."""
    titles = {t.id: t.title for t in topics}
    out: list[PastText] = []
    for row in sorted(_seed_rows(), key=lambda r: r["sent_on"], reverse=True):
        sent = date.fromisoformat(row["sent_on"])
        tid = row.get("topic_id")
        out.append(
            PastText(
                run_id=None,
                week_label=row["week_label"],
                title=titles.get(tid or "") or str(tid or ""),
                text=row["text"].strip(),
                kind="fixed" if tid in titles else ("own" if tid is None else "other"),
                topic_id=tid,
                sent_on=f"{sent.month}/{sent.day}",
                written_on=sent,
                key=f"mail:{row['mail_no']}",
                from_mail=True,
                mail_week=_short_week(row["week_label"]),
            )
        )
    return out


def past_tips(run_id: int) -> list[PastText]:
    topics = fixed_topics()
    by_id = {t.id: t for t in topics}
    rows = past_texts("tip", run_id, {t.id: t.title for t in topics})
    seen = {r.text: r for r in rows}
    for s in seed_texts(topics):
        if s.text in seen:  # 프로그램에서 같은 글을 다시 썼으면 그쪽 한 줄로
            seen[s.text].weeks += 1
            continue
        seen[s.text] = s
        rows.append(s)

    cats = categories(topics)
    topic_pos = {t.id: n for n, t in enumerate(topics)}

    def group_of(r: PastText) -> tuple[int, str]:
        t = by_id.get(r.topic_id or "")
        if t is not None:
            return cats.index(t.category), t.category
        if r.kind == "other":
            return len(cats), OTHER_GROUP
        return len(cats) + 1, OWN_GROUP

    def sort_key(r: PastText) -> tuple[int, int, str, int]:
        g, _ = group_of(r)
        newest = -(r.written_on.toordinal() if r.written_on else 0)
        return g, topic_pos.get(r.topic_id or "", len(topics)), r.topic_id or "", newest

    rows.sort(key=sort_key)
    warn_after: dict[str, date] = {
        t.id: t.basis_changed_on for t in topics if t.basis_changed_on is not None
    }
    first_of_topic: set[str] = set()
    for r in rows:
        r.group = group_of(r)[1]
        if r.topic_id and r.kind in ("fixed", "other"):
            r.older = r.topic_id in first_of_topic
            first_of_topic.add(r.topic_id)
        changed = warn_after.get(r.topic_id or "")
        r.basis_changed = bool(changed and r.written_on and r.written_on < changed)
    return rows


def warn_text() -> str:
    text: str = config()["texts"]["past_basis_changed"]
    return text
