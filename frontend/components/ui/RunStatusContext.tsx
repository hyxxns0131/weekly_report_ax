"use client";
// 보고 주차(실행)와 진행 현황을 layout 한 곳에서 읽어 사이드바 배지·맨 위 줄·단계 바·현황 화면·각 탭이 함께 쓴다 (KHS).
// 12/7 KHW: 맨 위 줄 드롭다운으로 지난 주차를 고르면 모든 화면이 그 주차로 바뀐다.
// 고른 주차는 이 탭(sessionStorage)에만 기억한다 → 프로그램을 새로 열면 항상 최신 주차부터.
// 12/7 결정: 이번 주는 날짜로 열린다. 읽을 때마다 "오늘 주차 열기"(POST /core/runs, 같은 주면 그대로)를 먼저 불러
// 월요일에 프로그램을 켜면 이번 주가 이미 생겨 있다. 마감 안 한 지난주는 목록에 그대로 남는다.
import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { createRun, getRunStatus, listRuns } from "../../lib/api/core";
import type { Run, RunStatus } from "../../lib/types/core";

const TEXT = {
  oldServer: "백엔드가 예전 버전이에요. 백엔드(uvicorn)를 껐다가 다시 켜 주세요.",
  loadFailed: "현황을 불러오지 못했습니다",
};

const SELECTED_KEY = "weekly.selectedRun";

export type RunStatusState =
  | { kind: "loading" }
  | { kind: "none" }
  | { kind: "error"; message: string }
  | { kind: "ok"; status: RunStatus };

interface Ctx {
  state: RunStatusState;
  reload: () => Promise<void>;
  /** 드롭다운 목록: 최신 주차가 먼저 */
  runs: Run[];
  /** 지금 보고 있는 주차가 최신 주차인지 */
  isLatest: boolean;
  /** 주차 고르기. null이면 최신 주차 */
  select: (runId: number | null) => void;
}

const RunStatusCtx = createContext<Ctx>({
  state: { kind: "loading" },
  reload: async () => undefined,
  runs: [],
  isLatest: true,
  select: () => undefined,
});

function storedId(): number | null {
  const v = Number(sessionStorage.getItem(SELECTED_KEY));
  return Number.isInteger(v) && v > 0 ? v : null;
}

export function RunStatusProvider({ refreshKey, children }: { refreshKey: string; children: ReactNode }) {
  const [state, setState] = useState<RunStatusState>({ kind: "loading" });
  const [runs, setRuns] = useState<Run[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const load = useCallback(async (wanted: number | null) => {
    try {
      await createRun(); // 오늘 주차가 없으면 만든다 (있으면 그대로)
      const list = await listRuns();
      setRuns(list);
      // 고른 주차가 목록에 없으면(지운 DB 등) 최신 주차로
      const run = list.find((r) => r.id === wanted) ?? list[0];
      if (!run) {
        setState({ kind: "none" });
        return;
      }
      const status = await getRunStatus(run.id);
      // 백엔드가 예전 버전이면(건수·단계가 없음) 화면이 깨지지 않게 안내만 한다
      if (!status.counts || !Array.isArray(status.steps)) {
        setState({ kind: "error", message: TEXT.oldServer });
        return;
      }
      setState({ kind: "ok", status });
    } catch (e) {
      setState({ kind: "error", message: e instanceof Error ? e.message : TEXT.loadFailed });
    }
  }, []);

  const reload = useCallback(() => load(storedId()), [load]);

  const select = useCallback(
    (runId: number | null) => {
      if (runId === null) sessionStorage.removeItem(SELECTED_KEY);
      else sessionStorage.setItem(SELECTED_KEY, String(runId));
      setSelectedId(runId);
      setState({ kind: "loading" });
      void load(runId);
    },
    [load],
  );

  // 화면을 옮길 때마다 건수를 새로 읽는다 (다른 화면에서 고친 내용이 배지·단계 바에 바로 보이게)
  useEffect(() => {
    setSelectedId(storedId());
    void reload();
  }, [reload, refreshKey]);

  const shownId = state.kind === "ok" ? state.status.run.id : selectedId;
  const isLatest = runs.length === 0 || shownId === null || runs[0].id === shownId;

  return (
    <RunStatusCtx.Provider value={{ state, reload, runs, isLatest, select }}>{children}</RunStatusCtx.Provider>
  );
}

export function useRunStatus(): Ctx {
  return useContext(RunStatusCtx);
}
