"""화주 목록이 바뀌면 열린 주의 고객사 판단을 자동으로 다시 한다 (12-12 KHS 요청 1).

드라이브에서 받아 온 화주 목록(계약 고객사 + 보고서용 고객사 등록)이 바뀌면(추가·삭제·키워드·품목·
제조사 변경) 마감 안 한 주의 고객사 판단(pipeline.rejudge)을 다시 돌린다. 예전에는 수집·선별
화면을 열어야 다시 판단해서 PC마다 △가 다르게 남았다.
- 판단에 쓰는 값만 비교한다(이름·페르소나는 빼고). 지문은 이 PC의 DB 옆 파일에 둔다(커밋 안 함).
- 다시 판단해도 담당자 값(final_*)과 자동 탭 ai_review 값은 남는다(match/service.match_item).
- 고객사 목록을 못 읽었으면(load_error) 아무것도 하지 않는다 (빈 목록으로 판단하면 판단이 지워짐).
- 부르는 곳: 고객사 목록 읽기(GET /settings/customers), 고객사 판단 읽기, b2용 결과 읽기,
  [드라이브에서 다시 받기]. 드라이브는 5분마다 다시 받으므로 그 사이 바뀐 것도 다음 호출에 반영된다.
"""

import hashlib
import json
import logging
import threading
from pathlib import Path

from app.b1_select.match.customers import Customer, load_customers, load_error
from app.core.config import get_settings
from app.core.storage import local_db

log = logging.getLogger(__name__)
_lock = threading.Lock()


def _path() -> Path:
    return get_settings().local_db_path.parent / "b1_customers_fingerprint.json"


def fingerprint(customers: list[Customer]) -> str:
    """판단에 쓰는 값만 모은 지문."""
    rows = sorted(
        (
            c.customer_id,
            sorted((k.origin_country or "", k.food_type, k.group or "") for k in c.keywords),
            sorted(c.makers),
            sorted(c.hs_codes),
            c.products.strip(),
            sorted(c.words),
        )
        for c in customers
    )
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode("utf-8")).hexdigest()


def _saved() -> str:
    try:
        return str(json.loads(_path().read_text(encoding="utf-8")).get("fingerprint", ""))
    except (OSError, ValueError):
        return ""


def _save(fp: str) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"fingerprint": fp}), encoding="utf-8")


def open_runs() -> list[int]:
    return [r.id for r in local_db.list_runs() if not r.closed_at]


def check() -> int:
    """화주 목록이 지난번과 다르면 열린 주를 다시 판단한다. 다시 판단한 주 수 (안 바뀌면 0)."""
    if load_error() or not _lock.acquire(blocking=False):
        return 0  # 못 읽었거나, 다른 요청이 이미 다시 판단하는 중
    try:
        fp = fingerprint(load_customers())
        if fp == _saved():
            return 0
        from app.b1_select.pipeline import rejudge

        runs = open_runs()
        for run_id in runs:
            rejudge(run_id)
        _save(fp)  # 다 끝난 뒤에 저장 (중간에 실패하면 다음에 다시)
        log.info("화주 목록이 바뀌어 열린 주 %d개를 다시 판단함", len(runs))
        return len(runs)
    except Exception as e:  # noqa: BLE001 - 읽기 요청을 막지 않는다. 다음 호출에 다시
        log.warning("화주 목록 변경 뒤 다시 판단 실패: %s", e)
        return 0
    finally:
        _lock.release()
