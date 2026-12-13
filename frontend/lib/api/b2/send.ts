// B2-05·08 승인·발송 API (KHW). 자동 발송 없음: 승인 → 발송 버튼.
import { apiFetch } from "../client";
import type { ArchiveHistoryItem, ArchiveRecord, ArchiveState, SendInfo } from "../../types/b2";
import type { MailDraft } from "../../types/core";

export const getSendInfo = () => apiFetch<SendInfo>("/b2/send/info");

export const toGmailDraft = (draftId: number) =>
  apiFetch<MailDraft>(`/b2/drafts/${draftId}/gmail-draft`, { method: "POST" });

export const approve = (draftId: number, acknowledgeWarnings: boolean) =>
  apiFetch<MailDraft>(`/b2/drafts/${draftId}/approve`, {
    method: "POST",
    body: JSON.stringify({ acknowledge_warnings: acknowledgeWarnings }),
  });

// Gmail로 보내기 (화면 버튼은 12/3에 뺌). 드라이브 저장은 주차 마감 때 따로 한다.
export const send = (draftId: number) => apiFetch<MailDraft>(`/b2/drafts/${draftId}/send`, { method: "POST" });

// B2-08 그 주 담당자용 요약 메일 1통을 드라이브 주 폴더에 저장 (주차 마감 때 자동, [다시 저장]). 12/10 SAMC
export const archiveWeek = (runId: number) =>
  apiFetch<ArchiveRecord>(`/b2/runs/${runId}/archive`, { method: "POST" });

// 지난 담당자용 요약 메일 이력 (최신 주가 먼저). 본문은 그 주 초안 목록에서 읽는다
export const getArchiveHistory = () => apiFetch<ArchiveHistoryItem[]>("/b2/archive/history");

// 직접 보낸 메일 "보냄" 표시 (주차 마감 체크리스트, 12/7). 승인 전이면 409, 되돌리기는 Gmail로 보낸 메일만 막힘
export const markSent = (draftId: number) => apiFetch<MailDraft>(`/b2/drafts/${draftId}/mark-sent`, { method: "POST" });
export const unmarkSent = (draftId: number) => apiFetch<MailDraft>(`/b2/drafts/${draftId}/unmark-sent`, { method: "POST" });

export const getArchive = (runId: number) => apiFetch<ArchiveState>(`/b2/runs/${runId}/archive`);
