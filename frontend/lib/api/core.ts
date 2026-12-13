// 공통 API (KHS): 상태 확인, 로그인(C-08), 주간 실행·현황(C-06)
import { apiFetch, clearToken, setToken } from "./client";
import type { AiProvider, AiStatus, AutoGmailOut, AutoJob, AutoStatus, AiTest, CloseCheck, ConnId, Freshness, ReannounceView, ConnStatus, Deadline, Health, Holiday, LoginOptions, LoginResponse, Me, NoticeAction, NoticeList, Run, RunStatus, SyncStatus } from "../types/core";

export const getHealth = () => apiFetch<Health>("/core/health");

export async function login(username: string, password: string): Promise<LoginResponse> {
  const res = await apiFetch<LoginResponse>("/core/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  setToken(res.token);
  return res;
}

export async function logout(): Promise<void> {
  try {
    await apiFetch<void>("/core/auth/logout", { method: "POST" });
  } finally {
    clearToken();
  }
}

export const getMe = () => apiFetch<Me>("/core/auth/me");

// 구글 계정으로 로그인 (C-08, 12/10 SAMC 6번). 구글이 서버로 돌려보낸 뒤 로그인 화면에 일회용 번호를 붙여 준다.
export const getLoginOptions = () => apiFetch<LoginOptions>("/core/auth/options");
export const googleStart = (returnTo: string) =>
  apiFetch<{ url: string }>(`/core/auth/google/start?return_to=${encodeURIComponent(returnTo)}`);
export async function googleFinish(code: string): Promise<LoginResponse> {
  const res = await apiFetch<LoginResponse>("/core/auth/google/finish", {
    method: "POST",
    body: JSON.stringify({ code }),
  });
  setToken(res.token);
  return res;
}

export const createRun = (referenceDate?: string) =>
  apiFetch<Run>("/core/runs", {
    method: "POST",
    body: JSON.stringify({ reference_date: referenceDate ?? null }),
  });

export const getLatestRun = () => apiFetch<Run | null>("/core/runs/latest");

// 보고 주차 드롭다운·주차 마감 (C-06, 12/7). 목록은 최신 주차가 먼저.
export const listRuns = () => apiFetch<Run[]>("/core/runs");
export const getCloseCheck = (runId: number) => apiFetch<CloseCheck>(`/core/runs/${runId}/close`);
/** 마감(메일을 다 예약했다는 기록)하고 그 주 실행을 돌려받는다. 안 보낸 메일이 있으면 409 */
export const closeRun = (runId: number) => apiFetch<Run>(`/core/runs/${runId}/close`, { method: "POST" });
export const reopenRun = (runId: number) => apiFetch<Run>(`/core/runs/${runId}/reopen`, { method: "POST" });

// 마감일과 공휴일 (12/10 KHW). 넣거나 지우면 마감 전 주의 마감일·수집 기간이 바로 바뀐다.
export const getDeadline = (runId: number) => apiFetch<Deadline>(`/core/runs/${runId}/deadline`);
export const addHoliday = (date: string, name: string) =>
  apiFetch<Holiday[]>("/core/holidays", { method: "POST", body: JSON.stringify({ date, name }) });
export const removeHoliday = (date: string) =>
  apiFetch<Holiday[]>(`/core/holidays/${date}`, { method: "DELETE" });
/** 그 주 마감일 직접 고르기. null이면 자동 마감일로 되돌림 (12-11) */
export const pickDeadline = (runId: number, date: string | null) =>
  apiFetch<Deadline>(`/core/runs/${runId}/deadline`, { method: "PUT", body: JSON.stringify({ date }) });

export const getRunStatus = (runId: number) => apiFetch<RunStatus>(`/core/runs/${runId}/status`);

// 알림 (C-06, DESIGN.md 3-2). 읽음·지움 기록자는 서버가 로그인 사용자로 채운다.
export const getNotices = (runId: number) => apiFetch<NoticeList>(`/core/runs/${runId}/notices`);
export const markNotice = (noticeId: string, action: NoticeAction, runId: number) =>
  apiFetch<unknown>(`/core/notices/${encodeURIComponent(noticeId)}`, {
    method: "PATCH",
    body: JSON.stringify({ action, run_id: runId }),
  });

// AI 연결 상태·연결 검사·모델 선택 (C-02)
export const getAiStatus = () => apiFetch<AiStatus>("/core/ai/status");

export const setAiChoice = (provider: AiProvider, model: string) =>
  apiFetch<AiStatus>("/core/ai/settings", {
    method: "PUT",
    body: JSON.stringify({ provider, model }),
  });

export const testAi = () => apiFetch<AiTest>("/core/ai/test", { method: "POST" });

// 연결 설정 (C-01)
export const getConnections = () => apiFetch<ConnStatus[]>("/core/connections");
export const testConnection = (id: ConnId) =>
  apiFetch<ConnStatus>(`/core/connections/${id}/test`, { method: "POST" });

// 보고서 자동 생성 (12/10): [메일 한 번에 만들기]는 뒤에서 돌고, 진행은 상태를 몇 초마다 읽는다
// runId: 맨 위 '보고 주차'에서 고른 주차 (12/12 HS). 없으면 오늘 날짜의 주차
const runQuery = (runId?: number | null) => (runId ? `?run_id=${runId}` : "");
export const getAutoReport = (runId?: number | null) =>
  apiFetch<AutoStatus>(`/core/auto-report/status${runQuery(runId)}`);
export const runAutoReport = (runId?: number | null) =>
  apiFetch<AutoJob>(`/core/auto-report/run${runQuery(runId)}`, { method: "POST" });
export const autoReportToGmail = (runId: number) =>
  apiFetch<AutoGmailOut>(`/core/auto-report/${runId}/to-gmail`, { method: "POST" });
export const remakeAutoMail = (runId?: number | null) =>
  apiFetch<AutoJob>(`/core/auto-report/remake${runQuery(runId)}`, { method: "POST" });
// 메일을 만든 뒤 자료가 바뀌었는지 (2번 보고서 자동 생성·4번 보고서·메일 탭 공용, 12/11)
export const getMailFreshness = (runId: number) => apiFetch<Freshness>(`/core/auto-report/${runId}/freshness`);
export const getAutoReannounce = (runId: number) =>
  apiFetch<ReannounceView>(`/core/auto-report/${runId}/reannounce`);
export const redoAutoReannounce = (runId: number) =>
  apiFetch<ReannounceView>(`/core/auto-report/${runId}/reannounce/redo`, { method: "POST" });

// PC끼리 작업 공유 (core/sync, 12/12 HS): 상태 보기, 지금 맞추기
export const getSync = () => apiFetch<SyncStatus>("/core/sync");
export const syncNow = () => apiFetch<SyncStatus>("/core/sync", { method: "POST" });
