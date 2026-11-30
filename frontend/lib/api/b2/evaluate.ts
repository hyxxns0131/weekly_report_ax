// B2-06 검증 API (KHW)
import { apiFetch } from "../client";
import type { EvalResult } from "../../types/core";
import type { EvalOut, GoldenInfo } from "../../types/b2";

export const getGoldenWeeks = () => apiFetch<GoldenInfo[]>("/b2/eval/weeks");

export const runEval = (runId: number, goldenId: string) =>
  apiFetch<EvalOut>("/b2/eval", { method: "POST", body: JSON.stringify({ run_id: runId, golden_week: goldenId }) });

export const getEval = (runId: number) => apiFetch<EvalResult | null>(`/b2/runs/${runId}/eval`);
