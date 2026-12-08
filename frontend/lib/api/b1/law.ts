// B1-12~14 법령 개정 화면 API (LSH)
import { apiFetch } from "../client";
import type { AiSummary, LawFetchResult, LawMatchRow, LawTarget } from "../../types/b1";
import type { LawChange } from "../../types/core";

export const fetchLaw = (runId: number) =>
  apiFetch<LawFetchResult>(`/b1/runs/${runId}/law`, { method: "POST" });

export const getLaw = (runId: number) => apiFetch<LawChange[]>(`/b1/runs/${runId}/law`);

export const saveLaw = (lawId: string, patch: { final_summary?: string; related_food_types?: string[] }) =>
  apiFetch<LawChange>(`/b1/law/${encodeURIComponent(lawId)}`, { method: "PATCH", body: JSON.stringify(patch) });

// 기간 밖 법령 재안내 허용 (12-04). 허용한 것만 메일 탭 재안내 고르기 목록에 나온다.
export const getReannounceAllowed = (runId: number) =>
  apiFetch<{ allowed_ids: string[] }>(`/b1/runs/${runId}/law/reannounce/allowed`);
export const setReannounceAllowed = (runId: number, lawId: string, allowed: boolean) =>
  apiFetch<{ allowed_ids: string[] }>(`/b1/runs/${runId}/law/${encodeURIComponent(lawId)}/reannounce`, {
    method: "PUT",
    body: JSON.stringify({ allowed }),
  });

// 법령 → 관련 고객사 (12-07). AI 후보(늘 검토 필요) + 담당자 추가·제외. 여러 곳을 한 번에 저장한다.
export const getLawMatches = (runId: number) => apiFetch<LawMatchRow[]>(`/b1/runs/${runId}/law/matches`);
export const setLawCustomers = (runId: number, lawId: string, customerIds: string[], matched: boolean) =>
  apiFetch<LawMatchRow[]>(`/b1/runs/${runId}/law/${encodeURIComponent(lawId)}/customers`, {
    method: "PUT",
    body: JSON.stringify({ customer_ids: customerIds, matched }),
  });

// 법령 대상 제품·조건 (12-09). 담당자 수정본이 있으면 그것, 없으면 AI 초안. 둘 다 비워 저장하면 AI 초안으로 돌아간다.
export const getLawTargets = (runId: number) => apiFetch<Record<string, LawTarget>>(`/b1/runs/${runId}/law/targets`);
export const saveLawTarget = (lawId: string, products: string, conditions: string) =>
  apiFetch<LawTarget>(`/b1/law/${encodeURIComponent(lawId)}/target`, {
    method: "PUT",
    body: JSON.stringify({ products, conditions }),
  });

// 법령·식약처 공문 AI 요약 {law id 또는 원문 항목 id: 요약}. GET은 저장된 것만, POST는 없는 것만 만든다(시간 걸림).
export const getSummaries = (runId: number) => apiFetch<Record<string, AiSummary>>(`/b1/runs/${runId}/summaries`);
export const buildSummaries = (runId: number) =>
  apiFetch<Record<string, AiSummary>>(`/b1/runs/${runId}/summaries`, { method: "POST" });
