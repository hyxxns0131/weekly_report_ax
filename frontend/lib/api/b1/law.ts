// B1-12~14 법령 개정 화면 API (LSH)
import { apiFetch } from "../client";
import type { AiSummary, LawFetchResult } from "../../types/b1";
import type { LawChange } from "../../types/core";

export const fetchLaw = (runId: number) =>
  apiFetch<LawFetchResult>(`/b1/runs/${runId}/law`, { method: "POST" });

export const getLaw = (runId: number) => apiFetch<LawChange[]>(`/b1/runs/${runId}/law`);

export const saveLaw = (lawId: string, patch: { final_summary?: string; related_food_types?: string[] }) =>
  apiFetch<LawChange>(`/b1/law/${encodeURIComponent(lawId)}`, { method: "PATCH", body: JSON.stringify(patch) });

// 법령·식약처 공문 AI 요약 {law id 또는 원문 항목 id: 요약}. GET은 저장된 것만, POST는 없는 것만 만든다(시간 걸림).
export const getSummaries = (runId: number) => apiFetch<Record<string, AiSummary>>(`/b1/runs/${runId}/summaries`);
export const buildSummaries = (runId: number) =>
  apiFetch<Record<string, AiSummary>>(`/b1/runs/${runId}/summaries`, { method: "POST" });
