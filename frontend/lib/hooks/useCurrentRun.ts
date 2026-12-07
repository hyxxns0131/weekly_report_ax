"use client";
// 지금 보고 있는 주차(실행) (KHS 공통). 화면마다 같은 run을 쓴다.
// 12/7 KHW: 가장 최근 run이 아니라 맨 위 줄 드롭다운에서 고른 주차다(기본은 최신 주차, RunStatusContext).
import { useRunStatus } from "../../components/ui/RunStatusContext";
import type { Run } from "../types/core";

export type RunState =
  | { kind: "loading" }
  | { kind: "none" }
  | { kind: "error"; message: string }
  | { kind: "ok"; run: Run };

export function useCurrentRun(): RunState {
  const { state } = useRunStatus();
  return state.kind === "ok" ? { kind: "ok", run: state.status.run } : state;
}
