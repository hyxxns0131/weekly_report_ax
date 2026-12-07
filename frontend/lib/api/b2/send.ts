// B2-05·08 승인·발송 API (KHW). 자동 발송 없음: 승인 → 발송 버튼.
import { apiFetch } from "../client";
import type { ArchiveRecord, ArchiveState, SendInfo } from "../../types/b2";
import type { MailDraft } from "../../types/core";

export const getSendInfo = () => apiFetch<SendInfo>("/b2/send/info");

export const toGmailDraft = (draftId: number) =>
  apiFetch<MailDraft>(`/b2/drafts/${draftId}/gmail-draft`, { method: "POST" });

export const approve = (draftId: number, acknowledgeWarnings: boolean) =>
  apiFetch<MailDraft>(`/b2/drafts/${draftId}/approve`, {
    method: "POST",
    body: JSON.stringify({ acknowledge_warnings: acknowledgeWarnings }),
  });

// 보낸 뒤 드라이브 보관까지 한다. 보관 실패는 getArchive의 error로 알 수 있다 (발송은 되돌리지 않음).
export const send = (draftId: number) => apiFetch<MailDraft>(`/b2/drafts/${draftId}/send`, { method: "POST" });

// B2-08 [드라이브에 보관]: 승인했거나 발송한 메일만
export const archiveDraft = (draftId: number) =>
  apiFetch<ArchiveRecord>(`/b2/drafts/${draftId}/archive`, { method: "POST" });

// 직접 보낸 메일 "보냄" 표시 (주차 마감 체크리스트, 12/7). 승인 전이면 409, 되돌리기는 Gmail로 보낸 메일만 막힘
export const markSent = (draftId: number) => apiFetch<MailDraft>(`/b2/drafts/${draftId}/mark-sent`, { method: "POST" });
export const unmarkSent = (draftId: number) => apiFetch<MailDraft>(`/b2/drafts/${draftId}/unmark-sent`, { method: "POST" });

export const getArchive = (runId: number) => apiFetch<ArchiveState>(`/b2/runs/${runId}/archive`);
