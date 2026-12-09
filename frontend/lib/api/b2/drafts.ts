// B2-02~04 메일 초안 API (KHW)
import { apiFetch } from "../client";
import type { DraftHistoryRow } from "../../types/b2";
import type { MailDraft } from "../../types/core";

export const makeDrafts = (runId: number) =>
  apiFetch<MailDraft[]>(`/b2/runs/${runId}/drafts`, { method: "POST" });

export const getDrafts = (runId: number) => apiFetch<MailDraft[]>(`/b2/runs/${runId}/drafts`);

export const saveDraft = (draftId: number, finalBody: string) =>
  apiFetch<MailDraft>(`/b2/drafts/${draftId}`, { method: "PATCH", body: JSON.stringify({ final_body: finalBody }) });

export const getHistory = (draftId: number) => apiFetch<DraftHistoryRow[]>(`/b2/drafts/${draftId}/history`);

// [복사]·메일 모양에서 고치기: 본문 글(저장 전이어도 됨)을 메일 HTML로 (표·글자 링크: "[글자](주소)"와 "출처")
// marks: 메일 모양에서 바로 고치기 화면용 — 줄·표 칸에 위치 표시(data-line, data-r·data-c)를 붙인다. 복사에는 쓰지 않는다.
export const getDraftHtml = (draftId: number, body?: string, marks = false) =>
  apiFetch<{ html: string; text: string }>(`/b2/drafts/${draftId}/html`, {
    method: "POST",
    body: JSON.stringify({ body: body ?? null, marks }),
  });
