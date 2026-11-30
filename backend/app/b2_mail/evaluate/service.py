"""B2-06 과거 보고서 대비 검증. 비교·계산만 한다(메일·발송과 무관)."""

import time

from app.b2_mail.evaluate import golden, metrics
from app.b2_mail.input import load_selection
from app.core.schema import EvalResult
from app.core.storage import repo


class NoGolden(Exception):
    pass


def run_eval(
    run_id: int, golden_id: str, token: str | None, source: str = "api"
) -> metrics.EvalOut:
    g = golden.find(golden_id)
    if g is None:
        raise NoGolden("과거 보고서 정답 자료가 없습니다(SAMC 전달 대기).")
    t0 = time.perf_counter()
    ws = load_selection(run_id, token, source)
    result = metrics.evaluate(run_id, g, ws, time.perf_counter() - t0)
    # 저장은 EvalResult 칸만 (항목별 판정·추출 정확성은 저장 칸이 없어 응답에만 담는다)
    repo.save_eval(EvalResult.model_validate(result.model_dump()))
    return result
