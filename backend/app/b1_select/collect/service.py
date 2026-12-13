"""B1-01~07 수집 처리 순서. 한 출처가 실패해도 다른 출처는 계속한다.

출처 → (공식 API | 게시판 화면 읽기: mode=auto | 수동 업로드 | 더미: mode=demo) → RawItem
     → 로컬 DB(raw_item·collect_log)
     ├ API에서 온 것만 서버 DB(Supabase pub_source_item)
     └ API + 화면 읽기 모두 구글 드라이브 보고서 보관 폴더/주 폴더/수집 원문 (12-08, drive_raw.py)
로컬 DB에 들어간 원문은 그대로 선별(B1-08) → 추출(B1-09) → 고객사 판단(B1-11)으로 이어진다.
화면 읽기는 API가 없는 게시판만 한다(정보마루 impfood_site.py, 식약처 mfds_board.py,
경인청 뉴스레터).
"""

import json
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from app.b1_select.collect import api_client, drive_raw, server_db
from app.b1_select.collect.base import CollectResult
from app.b1_select.collect.sources import (
    gyeongin_newsletter,
    impfood_inspection,
    impfood_law_policy,
    impfood_unfit,
    mfds_notice,
    supabase_public,
)
from app.core.config import REPO_ROOT
from app.core.schema import RawItem
from app.core.storage import local_db, repo

SOURCES_JSON = REPO_ROOT / "backend" / "config" / "b1" / "sources.json"

Collector = Callable[[int, date, date, dict[str, Any]], CollectResult]
# 출처 id → 수집기. 출처를 늘릴 때는 sources/에 파일을 추가하고 여기에 한 줄 더한다.
COLLECTORS: dict[str, Collector] = {
    impfood_unfit.SOURCE_ID: impfood_unfit.collect,
    impfood_inspection.SOURCE_ID: impfood_inspection.collect,
    impfood_law_policy.SOURCE_ID: impfood_law_policy.collect,
    mfds_notice.SOURCE_ID: mfds_notice.collect,
    gyeongin_newsletter.SOURCE_ID: gyeongin_newsletter.collect,
}


def source_config() -> list[dict[str, Any]]:
    data: dict[str, list[dict[str, Any]]] = json.loads(SOURCES_JSON.read_text(encoding="utf-8"))
    return data["sources"]


# 기간이 "겹치면 넣는" 출처 (검사지시: 시작일이 기간 전이어도 이번 주에 걸쳐 있으면 대상)
OVERLAP_SOURCES = {"impfood_inspection"}


def in_period(item: RawItem, start: date, end: date) -> bool:
    """게시일이 기간 안인지. 게시일이 없으면 통과(선별에서 검토 필요로, classify/no_date.py)."""
    if item.source.value in OVERLAP_SOURCES or item.posted_at is None:
        return True
    return start <= item.posted_at <= end


def keep_in_period(result: CollectResult, start: date, end: date) -> CollectResult:
    """저장 직전 기간 확인 (12-07 KHW 요청). 출처마다 거르는 방식이 달라도 여기서 한 번 더 본다."""
    kept = [i for i in result.items if in_period(i, start, end)]
    dropped = len(result.items) - len(kept)
    if not dropped:
        return result
    note = f"저장 전 기간 밖 {dropped}건 제외"
    return result.model_copy(
        update={"items": kept, "message": " · ".join(m for m in (result.message, note) if m)}
    )


def fetch_window(start: date, end: date) -> tuple[date, date]:
    """자동 수집 범위 = 지난 마감일 ~ 이번 마감일 (12-10 SAMC 답변).

    담당자는 마감일 17시쯤 받은 글로 보고서를 쓴다. 그 뒤에 올라온 마감일 글은 다음 주에 넣기로
    했으므로, 다음 주 수집은 지난 마감일(수집 기간 시작 전날)부터 다시 받는다.
    """
    return start - timedelta(days=1), end


def _other_week(item_id: str, run_id: int) -> bool:
    """이 원문을 다른 주 실행에서 이미 받았는지. 같은 주 이전 실행은 carry_over.py가 모은다."""
    old = repo.get_raw(item_id)
    if old is None or old.run_id == run_id:
        return False
    old_run, run = local_db.get_run(old.run_id), local_db.get_run(run_id)
    if old_run is None or run is None:
        return False
    return old_run.period_end != run.period_end


def only_after_deadline(run_id: int, result: CollectResult, start: date) -> CollectResult:
    """지난 마감일 글 중 지난주에 이미 받은 글은 뺀다. 남은 것 = 마감(17시) 뒤에 올라온 글.

    그대로 저장하면 같은 id라 지난주 보고서에서 이번 주로 옮겨져 버린다(INSERT OR REPLACE).
    """
    deadline = start - timedelta(days=1)
    kept: list[RawItem] = []
    late = known = 0
    for i in result.items:
        on_deadline = i.posted_at == deadline and i.source.value not in OVERLAP_SOURCES
        if on_deadline and _other_week(i.id, run_id):
            known += 1
            continue
        late += on_deadline
        kept.append(i)
    notes = [result.message]
    if late:
        notes.append(f"지난 마감일({deadline:%m/%d}) 마감 뒤 글 {late}건")
    if known:
        notes.append(f"지난주에 넣은 글 {known}건 제외")
    return result.model_copy(update={"items": kept, "message": " · ".join(m for m in notes if m)})


def fit_window(run_id: int, result: CollectResult, start: date, end: date) -> CollectResult:
    """자동 수집 결과를 이번 주 몫만 남긴다: 지난 마감일 ~ 이번 마감일, 지난주에 넣은 글 제외."""
    result = keep_in_period(result, *fetch_window(start, end))
    return only_after_deadline(run_id, result, start)


def _week_of(item_id: str, run_id: int) -> local_db.RunRow | None:
    """이 원문이 이미 들어 있는 "다른 주" 실행. 없거나 같은 주(다시 만든 실행)면 None."""
    old = repo.get_raw(item_id)
    if old is None or old.run_id == run_id:
        return None
    old_run, run = local_db.get_run(old.run_id), local_db.get_run(run_id)
    if old_run is None or run is None or old_run.period_end == run.period_end:
        return None
    return old_run


def keep_other_weeks(run_id: int, result: CollectResult, auto: bool) -> CollectResult:
    """다른 주에 이미 넣은 원문은 그 주에 둔다 (12-10 버그 수정).

    원문은 id 하나에 한 줄이라(INSERT OR REPLACE) 그대로 저장하면 지난주 줄이 이번 주로 옮겨진다.
    예) 12월 2주차에 보내고 마감한 검사지시(기간이 몇 달이라 매주 다시 받음)가 3주차 수집 때
    2주차에서 사라지고, 3주차에 새 항목처럼 또 뜬다. 자동 수집이 매일 돌아 거의 매주 생긴다.
    - 마감한 주의 원문: 언제나 그 주에 둔다(보낸 기록).
    - 마감 전 다른 주의 원문: 자동 수집이면 그 주에 둔다. 수동 업로드는 담당자가 일부러
      이번 주에 넣은 것이라 옮긴다(예전과 같음).
    """
    kept: list[RawItem] = []
    held: dict[str, int] = {}
    for i in result.items:
        w = _week_of(i.id, run_id)
        if w is not None and (w.closed_at or auto):
            held[w.week_label] = held.get(w.week_label, 0) + 1
            continue
        kept.append(i)
    if not held:
        return result
    note = "이미 넣은 주에 둔 글 " + ", ".join(f"{k} {n}건" for k, n in held.items())
    return result.model_copy(
        update={"items": kept, "message": " · ".join(m for m in (result.message, note) if m)}
    )


def save(
    run_id: int,
    result: CollectResult,
    period: tuple[date, date] | None = None,
    auto: bool = False,
) -> CollectResult:
    """period(수집 기간)가 있으면 이번 주 몫만 남겨 저장한다(fit_window). 없으면 이미 걸렀거나
    수동 업로드다. 수동 업로드는 담당자가 일부러 넣은 자료라 기간으로 거르지 않는다.
    어느 쪽이든 다른 주에 이미 넣은 원문은 그 주에서 빼 오지 않는다(keep_other_weeks)."""
    if period:
        result = fit_window(run_id, result, *period)
    result = keep_other_weeks(run_id, result, auto=auto or period is not None)
    for item in result.items:
        repo.save_raw(item)
    repo.save_collect_log(run_id, result.source, result.status, len(result.items), result.message)
    return result


def collect(run_id: int, selected: list[str] | None) -> list[CollectResult]:
    run = local_db.get_run(run_id)
    if run is None:
        raise KeyError(run_id)
    start, end = date.fromisoformat(run.period_start), date.fromisoformat(run.period_end)
    since = fetch_window(start, end)[0]  # 지난 마감일부터 다시 받는다
    results: list[CollectResult] = []

    # 1) Supabase 공개 정보 DB (PM이 적재한 것)
    if not selected or supabase_public.NAME in selected:
        results.append(save(run_id, supabase_public.collect(run_id, since, end), (start, end)))

    # 2) 출처별 수집기: sources.json의 mode(api | auto | gmail | demo | manual)를 따른다.
    #    api = API 설정이 있으면 API, 없으면 수동 업로드. demo = 늘 더미.
    for s in source_config():
        sid = s["id"]
        if selected and sid not in selected:
            continue
        if sid == "law_api":
            continue  # 법령은 법령 개정 단계(B1-12)에서 가져온다
        if not s.get("enabled"):
            results.append(
                save(run_id, CollectResult(source=sid, status="off", message="사용 안 함"))
            )
            continue
        collector = COLLECTORS.get(sid)
        if s.get("mode", "manual") == "manual" or collector is None:
            results.append(
                save(
                    run_id,
                    CollectResult(
                        source=sid, status="manual", message="자동 수집기 준비 전 → 수동 업로드"
                    ),
                )
            )
            continue
        try:
            result = collector(run_id, since, end, s)
        except Exception as e:  # noqa: BLE001 - 한 출처 실패가 전체를 멈추지 않게
            result = CollectResult(source=sid, status="failed", message=f"수집 실패: {e}")
        if result.status == "ok" and result.items:
            result = fit_window(run_id, result, start, end)  # 기간 밖은 드라이브에도 안 올림
        if result.status == "ok" and result.items and s.get("mode") != "demo":
            notes = (
                # Supabase는 공식 API 자료만, 드라이브는 게시판 화면 읽기까지 (12-08)
                server_db.save(result.items)
                if result.items and api_client.uses_api(sid, s)
                else "",
                drive_raw.save(end, sid, result.items),
            )
            result.message = " · ".join(m for m in (result.message, *notes) if m)
        results.append(save(run_id, result, auto=True))  # 이미 fit_window로 거름
    return results
