"""B1-01~07 같은 주 원문 모으기.

같은 보고 기간으로 실행을 다시 만들면, 출처에서 이미 내려간 글(예: 회수 API에서 빠진 글)이
새 실행에 없어 보고서에서 빠진다. 주간 보고서는 누락이 더 위험하므로(AGENTS.md 원칙 4)
그 주에 한 번 받은 원문은 최신 실행으로 모은다. 수집(collect/router.py)이 끝날 때 부른다.
"""

from app.core.storage import local_db, repo

PREVIOUS_RUNS = 30  # 같은 주 실행을 찾을 때 거슬러 보는 실행 수


def carry_over(run_id: int) -> int:
    """같은 보고 기간의 이전 실행에서 받은 원문을 이 실행으로 옮긴다. 옮긴 건수.

    원문 id가 같으면 한 건이라 옮기기만 하고, 선별·추출·판단의 final_* 값은 그대로 둔다
    (item_id 기준).
    """
    run = local_db.get_run(run_id)
    if run is None:
        return 0
    moved = 0
    for rid in range(run_id - 1, max(run_id - 1 - PREVIOUS_RUNS, 0), -1):
        old = local_db.get_run(rid)
        if old is None or (old.period_start, old.period_end) != (run.period_start, run.period_end):
            continue
        for item in repo.list_raw(rid):
            repo.save_raw(item.model_copy(update={"run_id": run_id}))
            moved += 1
    return moved
