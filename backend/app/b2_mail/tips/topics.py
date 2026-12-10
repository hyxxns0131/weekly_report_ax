"""B2-07 오늘의 팁 주제 (고정 주제 + 담당자가 추가한 주제).

- 기본 주제: config/b2/tips.json "fixed" (제안서 6번 예시 4개 + 과거 메일 팁 주제 6개, 12/5).
  주제마다 분야(category)가 있다 (12/10 KHW: 신고·서류 / 검사 / 표시·성분 / 영업·기타).
- 추가 주제·'기준 바뀐 날짜': 이 PC 파일 data/b2_tip_topics.json (커밋 안 함). tips.json 위에 얹는다
  (AI 설정이 data/ai_settings.json을 .env 위에 얹는 것과 같은 방식, AGENTS.md 7장 10).
- '이번 주 자료에서' 주제(부적합·검사지시)는 12/10 KHW 결정으로 지웠다. 메일의 부적합·검사지시
  섹션에서 이미 설명하니 팁에서 같은 말을 되풀이하게 된다. 그 주제로 예전에 저장한 글은
  '지난 팁'에서 그대로 불러올 수 있다(report/past.py).
- 근거 줄(basis)은 설정·담당자가 적은 값만 쓴다. AI가 만들지 않는다.
"""

import json
import re
import secrets
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import REPO_ROOT, get_settings

TIPS_JSON = REPO_ROOT / "backend" / "config" / "b2" / "tips.json"
STORE_NAME = "b2_tip_topics.json"
CUSTOM_PREFIX = "custom_"
_LINK = re.compile(r"https?://\S+")
_BASIS_MARKERS = ("근거:", "출처:")


class Topic(BaseModel):
    id: str
    title: str
    category: str  # 분야 (12/10)
    kind: str = "fixed"  # 예전 화면·응답과 같은 값 (이번 주 주제는 지웠다)
    custom: bool = False  # 담당자가 화면에서 추가한 주제 (고치기·지우기 가능)
    guide: str  # 무엇을 안내할지 (AI·담당자용 설명)
    basis: list[str]  # 근거·출처 줄 + 링크 (그대로 팁 끝에 붙는다)
    facts: list[str] = Field(default_factory=list)  # AI에게 주는 원문 사실 (지금은 비어 있음)
    basis_changed_on: date | None = None  # 근거(법령·기준)가 바뀐 날. 이 날 전 지난 글에 경고


class TopicIn(BaseModel):
    """[+ 주제 추가]·[고치기] 창 값. 기본 주제는 basis_changed_on만 바꿀 수 있다."""

    title: str = ""
    category: str = ""
    guide: str = ""
    links: list[str] = Field(default_factory=list)  # 근거 줄 ("자료 이름 https://…")
    basis_changed_on: date | None = None


class TopicProblem(ValueError):
    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


def config() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(TIPS_JSON.read_text(encoding="utf-8"))
    return data


def _store_path() -> Path:
    # 로컬 DB와 같은 폴더(data/). 테스트는 LOCAL_DB_PATH를 임시 폴더로 둔다.
    return Path(get_settings().local_db_path).parent / STORE_NAME


def _empty() -> dict[str, Any]:
    return {"added": [], "changed_on": {}}


def _load() -> dict[str, Any]:
    path = _store_path()
    if not path.exists():
        return _empty()
    try:
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _empty()
    data.setdefault("added", [])
    data.setdefault("changed_on", {})
    return data


def _save(data: dict[str, Any]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _changed(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def base_topics() -> list[Topic]:
    """tips.json의 기본 주제만 (이 PC에서 더한 값 없이)."""
    return [
        Topic(
            id=t["id"],
            title=t["title"],
            category=t["category"],
            guide=t["guide"],
            basis=t["basis"],
        )
        for t in config()["fixed"]
    ]


def fixed_topics() -> list[Topic]:
    """기본 주제 + 추가 주제, '기준 바뀐 날짜'를 얹은 목록. 추천·자동 생성도 이 목록을 쓴다."""
    store = _load()
    changed = store["changed_on"]
    added = [
        Topic(
            id=t["id"],
            title=t["title"],
            category=t["category"],
            custom=True,
            guide=t.get("guide", ""),
            basis=list(t.get("basis", [])),
        )
        for t in store["added"]
    ]
    out = [*base_topics(), *added]
    for t in out:
        t.basis_changed_on = _changed(changed.get(t.id))
    return out


def categories(topics: list[Topic] | None = None) -> list[str]:
    """분야 목록: 기본 4개 → 추가 주제에서 새로 생긴 분야 순서."""
    out: list[str] = list(config().get("categories", []))
    for t in topics if topics is not None else fixed_topics():
        if t.category not in out:
            out.append(t.category)
    return out


def _basis(links: list[str]) -> list[str]:
    lines = [ln.strip() for ln in links if ln.strip()]
    return [ln if ln.startswith(_BASIS_MARKERS) else f"출처: {ln}" for ln in lines]


def _check(body: TopicIn) -> tuple[str, str, list[str]]:
    t = config()["texts"]
    title, category = body.title.strip(), body.category.strip()
    if not title:
        raise TopicProblem(t["topic_no_title"])
    if not category:
        raise TopicProblem(t["topic_no_category"])
    basis = _basis(body.links)
    if not any(_LINK.search(b) for b in basis):  # 근거 없는 팁은 메일에서 빠진다 (AGENTS 0-6)
        raise TopicProblem(t["topic_no_link"])
    return title, category, basis


def _get(tid: str) -> Topic:
    return next(x for x in fixed_topics() if x.id == tid)


def _set_changed(store: dict[str, Any], tid: str, value: date | None) -> None:
    if value:
        store["changed_on"][tid] = value.isoformat()
    else:
        store["changed_on"].pop(tid, None)


def add_topic(body: TopicIn) -> Topic:
    title, category, basis = _check(body)
    store = _load()
    used = {t.id for t in base_topics()} | {t["id"] for t in store["added"]}
    tid = f"{CUSTOM_PREFIX}{secrets.token_hex(4)}"
    while tid in used:
        tid = f"{CUSTOM_PREFIX}{secrets.token_hex(4)}"
    row = {"id": tid, "title": title, "category": category, "guide": body.guide.strip()}
    store["added"].append({**row, "basis": basis})
    _set_changed(store, tid, body.basis_changed_on)
    _save(store)
    return _get(tid)


def update_topic(tid: str, body: TopicIn) -> Topic:
    """추가 주제는 모든 칸, 기본 주제는 '기준 바뀐 날짜'만 바꾼다."""
    store = _load()
    if tid in {t.id for t in base_topics()}:
        _set_changed(store, tid, body.basis_changed_on)
        _save(store)
        return _get(tid)
    row = next((t for t in store["added"] if t["id"] == tid), None)
    if row is None:
        raise TopicProblem(config()["texts"]["topic_not_found"], 404)
    title, category, basis = _check(body)
    row.update(title=title, category=category, guide=body.guide.strip(), basis=basis)
    _set_changed(store, tid, body.basis_changed_on)
    _save(store)
    return _get(tid)


def delete_topic(tid: str) -> None:
    """추가 주제만 지운다. 그 주제로 예전에 쓴 글은 '지난 팁'에 그대로 남는다."""
    t = config()["texts"]
    if tid in {x.id for x in base_topics()}:
        raise TopicProblem(t["topic_base_locked"], 409)
    store = _load()
    before = len(store["added"])
    store["added"] = [x for x in store["added"] if x["id"] != tid]
    if len(store["added"]) == before:
        raise TopicProblem(t["topic_not_found"], 404)
    store["changed_on"].pop(tid, None)
    _save(store)
