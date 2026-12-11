// B1-01~07 수집 화면 API (LSH)
import { apiFetch } from "../client";
import type { CollectResult, Freshness, ItemRow, SourceStatus, UploadRequest } from "../../types/b1";

export const upload = (runId: number, body: UploadRequest) =>
  apiFetch<CollectResult>(`/b1/runs/${runId}/upload`, { method: "POST", body: JSON.stringify(body) });

export const collect = (runId: number, sources?: string[]) =>
  apiFetch<CollectResult[]>(`/b1/runs/${runId}/collect`, {
    method: "POST",
    body: JSON.stringify({ sources: sources ?? null }),
  });

export const getSourceStatus = (runId: number) => apiFetch<SourceStatus[]>(`/b1/runs/${runId}/sources`);

export const getItems = (runId: number, label?: string) =>
  apiFetch<ItemRow[]>(`/b1/runs/${runId}/items${label && label !== "all" ? `?label=${label}` : ""}`);

// 3번 탭에서 고친 뒤 메일을 다시 만들어야 하는지 (12/11 KHS core API). 메일은 저절로 다시 만들지 않는다.
export const getFreshness = (runId: number) => apiFetch<Freshness>(`/core/auto-report/${runId}/freshness`);
