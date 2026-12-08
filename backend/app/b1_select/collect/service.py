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
from datetime import date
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
    """수집 기간 = 주차의 월~일. 게시일이 없으면 통과(선별에서 검토 필요로, classify/no_date.py)."""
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


def save(
    run_id: int, result: CollectResult, period: tuple[date, date] | None = None
) -> CollectResult:
    """period가 있으면(자동 수집) 기간 밖을 빼고 저장한다. 수동 업로드는 담당자가 일부러 넣은
    자료라 기간으로 거르지 않는다(router.upload는 period 없이 부른다)."""
    if period:
        result = keep_in_period(result, *period)
    for item in result.items:
        repo.save_raw(item)
    repo.save_collect_log(run_id, result.source, result.status, len(result.items), result.message)
    return result


def collect(run_id: int, selected: list[str] | None) -> list[CollectResult]:
    run = local_db.get_run(run_id)
    if run is None:
        raise KeyError(run_id)
    start, end = date.fromisoformat(run.period_start), date.fromisoformat(run.period_end)
    results: list[CollectResult] = []

    # 1) Supabase 공개 정보 DB (PM이 적재한 것)
    if not selected or supabase_public.NAME in selected:
        results.append(save(run_id, supabase_public.collect(run_id, start, end), (start, end)))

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
            result = collector(run_id, start, end, s)
        except Exception as e:  # noqa: BLE001 - 한 출처 실패가 전체를 멈추지 않게
            result = CollectResult(source=sid, status="failed", message=f"수집 실패: {e}")
        if result.status == "ok" and result.items and s.get("mode") != "demo":
            result = keep_in_period(result, start, end)  # 기간 밖은 드라이브에도 올리지 않는다
            notes = (
                # Supabase는 공식 API 자료만, 드라이브는 게시판 화면 읽기까지 (12-08)
                server_db.save(result.items)
                if result.items and api_client.uses_api(sid, s)
                else "",
                drive_raw.save(end, sid, result.items),
            )
            result.message = " · ".join(m for m in (result.message, *notes) if m)
        results.append(save(run_id, result, (start, end)))
    return results
