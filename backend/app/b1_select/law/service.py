"""B1-12~14 법령 개정 수집·요약·대조.

출처(같은 ID면 앞 출처 우선): 법제처 API → Supabase 공개 DB(pub_law_change).
12-11 KHW 요청: 구글 드라이브 법령 폴더(DRIVE_LAW_FOLDER_ID, 기업 공유본 '법령자료 (공유본)')는
출처에서 뺐다. 11/24 공유 뒤 바뀌지 않는 참고 자료라 새 법령이 나올 수 없다(실제 0건).
고른 법령은 보고서 보관 폴더의 주 폴더 '법령자료'에 저장한다(law/drive_upload.py).
법제처는 sources.json law_targets 기준으로 고시 이름 검색 + 식약처 고시 넓게 찾기
+ 법령(법률·시행령·시행규칙) 세 가지를 받는다.
고르는 기준은 new_in_force.py (12-08 공포·고시일 기준): 이번 주 공포된 법령만.
"곧 시행"(시행일이 다가오는 지난 개정)은 12-11에 없앴다. 고른 법령은 law/watch.py에 기록해
재안내 후보(law/announced.py)가 쓴다.

- sources.json law_api의 mode="demo"면 samples/b1_input/demo/law_api/*.json
  (저장해 둔 응답)만 읽는다.
  외부 호출(법제처·Supabase)을 하지 않으므로 LAW_API_OC가 없어도 돈다.
- mode="auto"면 위 두 출처(법제처 API → Supabase)를 읽는다.
  단, LAW_API_OC가 비어 있으면 더미(demo)로 돈다.
  .env에 OC를 넣으면 바로 법제처 OPEN API로 바뀐다 (수집 출처들과 같은 규칙).
한 출처가 실패해도 다른 출처는 계속하고, 실패 이유를 돌려준다.
담당자가 고친 final_summary·related_food_types는 덮어쓰지 않는다.
"""

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.b1_select.law import (
    crosscheck,
    drive_upload,
    law_api,
    new_in_force,
    notices,
    summarize,
    watch,
)
from app.core.config import REPO_ROOT, get_settings
from app.core.schema import LawChange
from app.core.storage import local_db, public_db, repo

SOURCES_JSON = REPO_ROOT / "backend" / "config" / "b1" / "sources.json"


class LawFetchResult(BaseModel):
    window_start: date
    window_end: date
    found: int
    added: int
    errors: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)  # 실패가 아닌 안내 (예: 건너뛴 드라이브 문서)
    # 법제처 자체가 실패했는지 (12-12): 출처 줄 '✖ 수집 실패'와 같은 기준.
    # 화면 진행 막대도 이걸로 센다
    failed: bool = False


def law_source() -> dict[str, Any]:
    data = json.loads(SOURCES_JSON.read_text(encoding="utf-8"))
    cfg: dict[str, Any] = next((s for s in data["sources"] if s["id"] == "law_api"), {})
    return cfg


def _demo_dir(cfg: dict[str, Any]) -> Path:
    raw = cfg.get("demo_file") or "samples/b1_input/demo/law_api"
    p = Path(raw)
    return p if p.is_absolute() else REPO_ROOT / p


def _from_demo(cfg: dict[str, Any], errors: list[str]) -> list[LawChange]:
    """저장해 둔 응답 파일 하나 = {"search": 검색 결과 1행, "detail": 본문}."""
    folder = _demo_dir(cfg)
    files = sorted(folder.glob("*.json")) if folder.is_dir() else []
    if not files:
        errors.append(f"법령 데모 응답 없음: {folder.name}")
        return []
    out: list[LawChange] = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            out.append(summarize.from_admrul(data["search"], data.get("detail")))
        except (OSError, ValueError, KeyError, TypeError) as e:
            errors.append(f"{f.name}: 형식 오류 {e}")
    return out


def law_targets() -> dict[str, Any]:
    data = json.loads(SOURCES_JSON.read_text(encoding="utf-8"))
    out: dict[str, Any] = data.get("law_targets", {})
    return out


def targets() -> list[str]:
    out: list[str] = law_targets().get("admrul", [])
    return out


def _key(text: str) -> str:
    return "".join(text.split())


def _in_window(row: dict[str, Any], start: date, end: date) -> bool:
    """이번 주 법령(발령·공포일이 기간 안)인 검색 행인가."""
    prom = summarize._date(row.get("발령일자") or row.get("공포일자"))
    eff = summarize._date(row.get("시행일자"))
    return new_in_force.keep_dates(prom, eff, start, end)


def _admrul(row: dict[str, Any], lo: date, hi: date, errors: list[str]) -> LawChange:
    """고를 행정규칙만 본문(제개정 이유)을 부른다. 나머지는 검색 행만으로 만든다."""
    detail = None
    serial = str(row.get("행정규칙일련번호") or "")
    if serial and _in_window(row, lo, hi):
        try:
            detail = law_api.admrul_detail(serial)
        except law_api.LawApiError as e:
            errors.append(f"{row.get('행정규칙명')} 본문: {e}")
    return summarize.from_admrul(row, detail)


def _admrul_by_name(lo: date, hi: date, errors: list[str]) -> list[LawChange]:
    out: list[LawChange] = []
    for q in targets():
        try:
            out.extend(_admrul(row, lo, hi, errors) for row in law_api.search_admrul(q))
        except law_api.LawApiError as e:
            errors.append(str(e))
            break  # OC·IP 문제면 다른 검색어도 같은 이유로 실패한다
    return out


def _admrul_by_org(
    cfg: dict[str, Any], lo: date, hi: date, seen: set[str], errors: list[str]
) -> list[LawChange]:
    """소관부처 고시를 발령일로 넓게 받아, 종류·이름 단어·공포일·시행일로 거른다."""
    org = str(cfg.get("org") or "")
    if not org:
        return []
    kinds = set(cfg.get("org_admrul_kinds") or [])
    words = [str(w) for w in cfg.get("org_admrul_keywords") or []]
    since = lo - timedelta(days=int(cfg.get("org_admrul_lookback_days") or 365))
    try:
        rows = law_api.search_admrul_issued(org, since, hi)
    except law_api.LawApiError as e:
        errors.append(f"법제처 고시(소관부처): {e}")
        return []
    out: list[LawChange] = []
    for row in rows:
        name = str(row.get("행정규칙명") or "")
        if f"law:{row.get('행정규칙일련번호')}" in seen or not _in_window(row, lo, hi):
            continue
        if kinds and row.get("행정규칙종류") not in kinds:
            continue
        if words and not any(w in name for w in words):
            continue
        out.append(_admrul(row, lo, hi, errors))
    return out


def _laws(cfg: dict[str, Any], lo: date, hi: date, errors: list[str]) -> list[LawChange]:
    """법령(법률·시행령·시행규칙): 소관부처 + 공포일이 기간 안으로 받아
    대상 이름이 든 것만. lo~hi는 보고 기간."""
    org = str(cfg.get("org") or "")
    names = [_key(str(n)) for n in cfg.get("law") or [] if str(n).strip()]
    if not (org and names):
        return []
    try:
        rows = law_api.search_law_promulgated(org, new_in_force.last_deadline(lo), hi)
    except law_api.LawApiError as e:
        errors.append(f"법제처 법령: {e}")
        return []
    out: list[LawChange] = []
    seen: set[str] = set()
    for row in rows:
        if not any(n in _key(str(row.get("법령명한글") or "")) for n in names):
            continue
        key = str(row.get("법령일련번호") or row.get("법령ID") or "")
        if key in seen:
            continue
        seen.add(key)
        detail = None
        mst = str(row.get("법령일련번호") or "")
        if mst:
            try:
                detail = law_api.law_detail(mst)
            except law_api.LawApiError as e:
                errors.append(f"{row.get('법령명한글')} 본문: {e}")
        out.append(summarize.from_law(row, detail))
    return out


def _from_law_api(lo: date, hi: date, errors: list[str]) -> list[LawChange]:
    """법제처: 고시 이름 검색 → 소관부처 고시 넓게 찾기 → 법령. lo~hi는 보고 기간."""
    if not get_settings().law_api_oc:
        return []  # 법제처 API를 안 쓰면(OC 비움) 조용히 건너뛴다
    cfg = law_targets()
    out = _admrul_by_name(lo, hi, errors)
    if any("검증 실패" in e or "LAW_API_OC" in e for e in errors):
        return out  # OC·IP 문제면 나머지도 같은 이유로 실패한다
    out += _admrul_by_org(cfg, lo, hi, {c.id for c in out}, errors)
    out += _laws(cfg, lo, hi, errors)
    return out


def _from_supabase(errors: list[str]) -> list[LawChange]:
    try:
        return [summarize.from_public_row(r) for r in public_db.select("pub_law_change")]
    except Exception as e:  # noqa: BLE001
        errors.append(f"Supabase pub_law_change: {e}")
        return []


def _known_last_week(run_id: int, start: date) -> set[str]:
    """지난주(마감일 = 이번 수집 시작 전날) 회차에 이미 저장된 법령 id."""
    deadline = new_in_force.last_deadline(start).isoformat()
    return {
        c.id
        for r in local_db.list_runs()
        if r.id != run_id and r.period_end[:10] == deadline
        for c in repo.list_law(r.id)
    }


def only_after_deadline(
    run_id: int, laws: list[LawChange], start: date, notes: list[str]
) -> list[LawChange]:
    """지난 마감일 법령 중 지난주에 이미 받은 것은 뺀다 (출처 수집 only_after_deadline과 같은 규칙).
    남은 것 = 지난주 마감 뒤에 법제처에 올라온 법령 → 이번 주 새 법령."""
    deadline = new_in_force.last_deadline(start)
    known = _known_last_week(run_id, start)
    kept: list[LawChange] = []
    late = dropped = 0
    for c in laws:
        on_deadline = (c.promulgated_at or c.effective_at) == deadline
        if on_deadline and c.id in known:
            dropped += 1
            continue
        late += on_deadline
        kept.append(c)
    if late:
        notes.append(f"지난 마감일({deadline:%m/%d}) 마감 뒤 법령 {late}건")
    if dropped:
        notes.append(f"지난주에 넣은 법령 {dropped}건 제외")
    return kept


def _log(
    run_id: int,
    demo: bool,
    from_api: list[LawChange],
    api_errors: list[str],
    picked: list[LawChange],
    errors: list[str],
) -> bool:
    """법제처 결과를 다른 출처처럼 수집 기록(collect_log)에 남긴다 (12-12 KHW).

    화면 출처 줄에 '법제처 법령·고시 개정 ✔ 수집 / ✖ 수집 실패'로 보이고, 새로고침·탭 이동
    뒤에도 실패 경고가 남는다(전에는 응답에만 있어 화면을 다시 열면 사라졌다).
    다시 받아 성공하면 바뀐다. 법제처에서 한 건도 못 받고 법제처 오류(api_errors)가 있으면
    실패(등록 IP·OC 문제 등). 일부 본문만 실패했거나 Supabase 같은 다른 곳만 실패하면 수집으로 본다.
    errors(전체)는 마우스를 올리면 보이는 메시지로만 쓴다. 실패했는지 돌려준다.
    """
    count = len([c for c in picked if not notices.is_notice(c)])
    failed = not demo and bool(api_errors) and not from_api
    message = " · ".join(errors) if errors else f"법령 {count}건"
    repo.save_collect_log(run_id, "law_api", "failed" if failed else "ok", count, message)
    return failed


def fetch(run_id: int) -> LawFetchResult:
    run = local_db.get_run(run_id)
    if run is None:
        raise KeyError(run_id)
    start, end = date.fromisoformat(run.period_start), date.fromisoformat(run.period_end)
    errors: list[str] = []
    notes: list[str] = []
    cfg = law_source()
    s = get_settings()
    demo = cfg.get("mode") == "demo" or not s.law_api_oc
    from_api: list[LawChange] = []
    api_errors: list[str] = []  # 법제처 오류만 (실패 판정용, Supabase 오류는 따로)
    if demo:
        found = {c.id: c for c in _from_demo(cfg, errors)}
    else:
        from_api = _from_law_api(start, end, api_errors)
        errors.extend(api_errors)
        found = {c.id: c for c in from_api}
        for c in _from_supabase(errors):
            found.setdefault(c.id, c)
    picked = new_in_force.pick(list(found.values()), start, end)
    picked = only_after_deadline(run_id, picked, start, notes)
    watch.remember(picked)  # 재안내 후보(law/announced.py)가 쓰는 한 번 본 법령 기록
    picked = crosscheck.crosscheck(picked, notices=[])
    # 식약처 공지를 읽었으면 법제처와 이름으로 대조만 한다 (B1-14). 공지는 항목 카드로 (12-09)
    raws = notices.raw_notices(run_id)
    if raws:
        for c in picked:
            c.crosscheck_note = notices.NOTE_API_ONLY
    picked = notices.merge(picked, raws)
    existing = {c.id: c for c in repo.list_law(run_id)}
    for c in picked:
        old = existing.get(c.id)
        if old:
            c.final_summary = old.final_summary
            c.related_food_types = old.related_food_types
        repo.save_law(run_id, c)
    if not demo:  # 법제처에서 받은 이번 주 법령을 드라이브 주 폴더 '법령자료'에도 (12-11)
        note = drive_upload.save(end, [c for c in picked if not notices.is_notice(c)])
        if note:
            notes.append(note)
    failed = _log(run_id, demo, from_api, api_errors, picked, errors)
    lo, hi = new_in_force.window(start, end)
    return LawFetchResult(
        window_start=lo,
        window_end=hi,
        found=len(found),
        added=len(picked),
        errors=errors,
        notes=notes,
        failed=failed,
    )
