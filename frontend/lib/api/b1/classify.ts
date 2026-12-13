// B1-08 선별 화면 API (LSH)
import { apiFetch } from "../client";
import type { AnalyzeResult } from "../../types/b1";
import type { Label, Selection } from "../../types/core";

export const analyze = (runId: number) =>
  apiFetch<AnalyzeResult>(`/b1/runs/${runId}/analyze`, { method: "POST" });

export const setLabel = (itemId: string, finalLabel: Label) =>
  apiFetch<Selection>(`/b1/items/${encodeURIComponent(itemId)}/selection`, {
    method: "PATCH",
    body: JSON.stringify({ final_label: finalLabel }),
  });

// 분류는 그대로 두고 부적합·검사지시의 고객사 판단·AI 라벨만 지금 기준으로 다시 (화면 열 때 자동)
export const rejudge = (runId: number) =>
  apiFetch<{ checked: number; changed: number }>(`/b1/runs/${runId}/rejudge`, { method: "POST" });
