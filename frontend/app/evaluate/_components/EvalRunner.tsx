"use client";
// B2-06 검증 실행 (KHW). 주차 이름은 메일과 우리 계산이 다를 수 있어 보고 기간 날짜로 정답을 고른다.
import { useEffect, useState } from "react";
import { Badge } from "../../../components/ui/Badge";
import { EmptyState } from "../../../components/ui/EmptyState";
import { color } from "../../../components/ui/tokens";
import { getGoldenWeeks, runEval } from "../../../lib/api/b2/evaluate";
import type { EvalOut, GoldenInfo } from "../../../lib/types/b2";
import type { Run } from "../../../lib/types/core";
import { overlaps } from "./format";

const TEXT = {
  pick: "비교할 과거 보고서:",
  run: "검증 실행",
  running: "계산 중…",
  empty:
    "과거 보고서 정답 자료가 없습니다(SAMC 전달 대기). samples/past_reports/ 에 비식별 정답 JSON을 넣으면 검증할 수 있습니다.",
  virtual: "가상 정답",
  noOverlap: "⚠ 이번 실행의 보고 기간과 겹치지 않는 정답입니다. 다른 주를 비교하면 점수가 낮게 나옵니다.",
  fail: "검증하지 못했습니다",
};

export function EvalRunner({
  run,
  onResult,
  onGoldens,
}: {
  run: Run;
  onResult: (r: EvalOut) => void;
  onGoldens: (g: GoldenInfo[]) => void;
}) {
  const [goldens, setGoldens] = useState<GoldenInfo[] | null>(null);
  const [pick, setPick] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getGoldenWeeks()
      .then((g) => {
        setGoldens(g);
        onGoldens(g);
        const same = g.find((x) => overlaps(x.period_start, x.period_end, run.period_start, run.period_end));
        setPick((same ?? g[0])?.id ?? "");
      })
      .catch(() => setGoldens([]));
  }, [run.period_start, run.period_end, onGoldens]);

  if (goldens !== null && goldens.length === 0) return <EmptyState message={TEXT.empty} />;
  const chosen = goldens?.find((g) => g.id === pick);
  const off = chosen && !overlaps(chosen.period_start, chosen.period_end, run.period_start, run.period_end);

  return (
    <div style={{ marginBottom: 16 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        {TEXT.pick}
        <select value={pick} onChange={(e) => setPick(e.target.value)}>
          {(goldens ?? []).map((g) => (
            <option key={g.id} value={g.id}>
              {g.week_label} ({g.period_start} ~ {g.period_end}) · 정답 {g.item_count}건
            </option>
          ))}
        </select>
        {chosen?.virtual && <Badge tone="muted">{TEXT.virtual}</Badge>}
        <button
          type="button"
          className="primary"
          disabled={!pick || busy}
          onClick={async () => {
            setBusy(true);
            try {
              onResult(await runEval(run.id, pick));
              setError(null);
            } catch (e) {
              setError(e instanceof Error ? e.message : TEXT.fail);
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? TEXT.running : TEXT.run}
        </button>
      </div>
      {off && <p style={{ color: color.warning, margin: "8px 0 0" }}>{TEXT.noOverlap}</p>}
      {error && <p style={{ color: color.danger, margin: "8px 0 0" }}>✖ {TEXT.fail}: {error}</p>}
    </div>
  );
}
