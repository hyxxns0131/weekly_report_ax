"""AI 교차검증 순서: 고르기 → 두 AI 묻기 → 비교 → (다르면) 재질문 1번 → 비교 → 반영·기록.

자리 (12-12 사용자 결정): 규칙 판단 바로 다음, 사람·ai_review가 확정하기 전.
- pipeline.analyze 끝에서 부른다 → 선별 탭 [분석], 자동 수집, 보고서 자동 생성 ①이 모두 지난다.
- 추출 칸을 고치면(after_extracted) 그 정보만 다시 묻는다 (입력이 바뀜).
- 규칙만 다시 돌 때(rejudge: 화면 열 때, after_selection)는 AI를 다시 부르지 않고
  저장해 둔 답(data/b1_cross_check.json)을 다시 붙인다(replay). 규칙 판단이 AI 후보를 지우기 때문.

- 두 회사 중 하나라도 키가 없거나 AI가 꺼져 있으면 전체를 끈다. 한쪽만으로 돌리지 않는다.
- AI 호출은 스레드에서 하고(정보 여러 건을 같이), DB 쓰기는 모두 끝난 뒤 한 곳에서 한다.
- 마감한 주차는 바꾸지 않는다 (라우터가 409).
"""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.b1_select.match.cross_check import ask, compare, store, targets
from app.b1_select.match.customers import Customer, load_customers, load_error, names
from app.core import llm
from app.core.config import REPO_ROOT, get_settings
from app.core.storage import repo

log = logging.getLogger(__name__)
CONFIG = REPO_ROOT / "backend" / "config" / "b1" / "cross_check.json"
WORD = {"openai": "OpenAI", "claude": "Claude"}


class ItemOutcome(BaseModel):
    item_id: str
    title: str = ""
    reasked: bool = False
    target: str = ""  # agree_target · agree_not_target · split · failed
    customers: list[compare.CustomerVerdict] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CrossCheckResult(BaseModel):
    ok: bool = True
    message: str = ""
    items: int = 0
    agreed: int = 0  # 두 AI가 처음부터 같음
    agreed_after_reask: int = 0
    split: int = 0  # 재질문 뒤에도 다름
    failed: int = 0  # 한쪽 이상 실패
    added: int = 0  # 새 △ 후보 고객사
    lowered: int = 0  # 두 AI 무관으로 내린 △
    skipped: int = 0  # 개수 제한으로 못 본 정보
    models: dict[str, str] = Field(default_factory=dict)
    outcomes: list[ItemOutcome] = Field(default_factory=list)


def config() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(CONFIG.read_text(encoding="utf-8"))
    return data


def off_reason() -> str:
    """교차검증을 못 하는 이유. 할 수 있으면 빈 글."""
    if not config().get("enabled", True):
        return "AI 교차검증이 꺼져 있어요 (config/b1/cross_check.json)"
    if not get_settings().llm_enabled:
        return "AI가 꺼져 있어요 (LLM_ENABLED)"
    missing = [WORD[p] for p in ask.PROVIDERS if not llm.key_set(p)]
    if missing:
        return f"{'·'.join(missing)} 키가 없어 교차검증을 쓸 수 없어요 (두 AI 키가 모두 필요)"
    if load_error():
        return "고객사 목록을 읽지 못했어요"
    return ""


def _data(item_id: str, profiles: list[dict[str, Any]], body_chars: int) -> tuple[dict, str]:
    raw = repo.get_raw(item_id)
    ext = repo.get_extracted(item_id)
    sel = repo.get_selection(item_id)
    title, body = (raw.title, raw.body) if raw else ("", "")
    item = {
        "title": title,
        "body": body[:body_chars],
        "category": str(sel.final_category or sel.ai_category) if sel else None,
        "product": (ext.product_name_ko or ext.product_name_en) if ext else None,
        "food_type": (ext.food_type_std or ext.food_type_raw) if ext else None,
        "origin_country": ext.origin_country if ext else None,
        "maker": ext.maker if ext else None,
        "violation": ext.violation if ext else None,
    }
    return {"item": item, "customers": profiles}, f"{title}\n{body}"


def _work(
    t: targets.Target, customers: list[Customer], name_map: dict[str, str], cfg: dict[str, Any]
) -> tuple[ItemOutcome, compare.TargetVerdict, dict[str, Any]]:
    """한 정보: 두 AI 묻기 → 다르면 재질문. DB에 쓰지 않는다."""
    version = cfg.get("prompt_version", store.PROMPT_VERSION)
    temp = cfg.get("temperature")
    data, source = _data(t.item_id, targets.profiles(customers, t.customer_ids), cfg["body_chars"])
    first = ask.ask_both(data, name_map, t.customer_ids, source, version, temp)
    final, reasked = first, False
    if not compare.failed(first) and not compare.same(first):
        final = ask.reask_both(data, first, name_map, t.customer_ids, source, version, temp)
        reasked = True
    out = ItemOutcome(
        item_id=t.item_id,
        title=data["item"]["title"][:80],
        reasked=reasked,
        target=compare.target(final).verdict,
        customers=compare.customers(final, t.customer_ids),
        errors=[f"{WORD[p]}: {r.error}" for p, r in final.items() if r.error],
        warnings=[f"{WORD[p]}: {w}" for p, r in final.items() for w in r.warnings],
    )
    record = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "prompt_version": version,
        "sent_customers": t.customer_ids,
        "first": {p: r.model_dump() for p, r in first.items()},
        "reask": {p: r.model_dump() for p, r in final.items()} if reasked else None,
        "result": out.model_dump(exclude={"title"}),
    }
    return out, compare.target(final), record


def run(run_id: int, item_ids: set[str] | None = None) -> CrossCheckResult:
    """item_ids를 주면 그 정보만 본다 (추출 칸을 고친 뒤)."""
    why = off_reason()
    if why:
        return CrossCheckResult(ok=False, message=why)
    cfg = config()
    customers = load_customers()
    todo, skipped = targets.pick(run_id, customers, int(cfg.get("max_items", 60)), item_ids)
    res = CrossCheckResult(
        skipped=skipped, models={WORD[p]: llm.model_for(p) for p in ask.PROVIDERS}
    )
    if not todo:
        res.message = "AI가 다시 볼 정보가 없어요 (모두 확정됐거나 판단할 고객사가 없음)"
        return res
    name_map = names()
    with ThreadPoolExecutor(max_workers=int(cfg.get("parallel_items", 4))) as pool:
        done = list(pool.map(lambda t: (t, *_work(t, customers, name_map, cfg)), todo))
    for t, out, tv, record in done:
        res.items += 1
        if out.target == "failed":
            res.failed += 1
        elif any(v.verdict == "split" for v in out.customers) or out.target == "split":
            res.split += 1
        elif out.reasked:
            res.agreed_after_reask += 1
        else:
            res.agreed += 1
        n = store.apply_customers(t.item_id, out.customers)
        res.added += n["added"]
        res.lowered += n["lowered"]
        store.apply_label(t.item_id, t.category, tv)
        store.save_log(run_id, t.item_id, record)
        res.outcomes.append(out)
    res.message = (
        f"AI 교차검증 {res.items}건: 일치 {res.agreed} · 재질문 뒤 일치 {res.agreed_after_reask}"
        f" · 의견 갈림 {res.split} · 확인 못 함 {res.failed}"
        f" (새 후보 고객사 {res.added}곳, 무관으로 내림 {res.lowered}곳)"
        + (f" · 개수 제한으로 {skipped}건 남음" if skipped else "")
    )
    return res


def replay(run_id: int, item_ids: set[str] | None = None) -> int:
    """저장해 둔 교차검증 답을 다시 붙인다 (AI를 부르지 않음). 붙인 정보 수."""
    from app.b1_select.match.customers import live_ids

    alive = live_ids()
    n = 0
    for item_id, record in store.load_log().get(str(run_id), {}).items():
        if item_ids is not None and item_id not in item_ids:
            continue
        sel = repo.get_selection(item_id)
        if sel is None or sel.final_label is not None:
            continue
        result = record.get("result") or {}
        verdicts = [
            compare.CustomerVerdict.model_validate(v)
            for v in result.get("customers", [])
            if alive is None or v.get("customer_id") in alive
        ]
        store.apply_customers(item_id, verdicts)
        tv = compare.TargetVerdict(verdict=result.get("target") or "failed")
        store.apply_label(item_id, sel.final_category or sel.ai_category, tv)
        n += 1
    return n


def after_analyze(run_id: int) -> str:
    """분석 끝에서 부른다. 못 쓰거나 실패해도 분석은 그대로 끝낸다 (규칙 결과가 남음)."""
    try:
        res = run(run_id)
    except Exception as e:  # noqa: BLE001 - AI 쪽 문제로 분석 전체를 멈추지 않는다
        log.warning("AI 교차검증 실패: %s", e)
        return f"AI 교차검증 실패: {e.__class__.__name__}"
    return res.message
