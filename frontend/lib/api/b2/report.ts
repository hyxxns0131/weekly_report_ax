// B2-01 보고서 조립 API (KHW)
import { apiFetch } from "../client";
import type { PastText, ReannounceOption, ReportOut, SectionId } from "../../types/b2";

export const buildReport = (runId: number) =>
  apiFetch<ReportOut>(`/b2/runs/${runId}/report`, { method: "POST" });

// 저장해 둔 재안내 글 (없으면 text=null). 화면이 다시 열려도 본문에 채운다.
export const getReannounce = (runId: number) =>
  apiFetch<{ text: string | null }>(`/b2/runs/${runId}/report/reannounce`);

// 새 개정이 없는 주에 섹션 2에 넣을 재안내 글 (null이면 지움). 저장 후 보고서를 다시 조립해야 반영된다.
export const setReannounce = (runId: number, text: string | null) =>
  apiFetch<{ text: string | null }>(`/b2/runs/${runId}/report/reannounce`, {
    method: "PUT",
    body: JSON.stringify({ text }),
  });

// 재안내 칸 고르기 목록: 법령 화면에서 [재안내 허용하기]를 누른 지난 개정 (b1 #96), 메일 양식 글로
// [지난 재안내 불러오기]: 예전 주에 저장한 재안내 글 (지금 주 제외, 최신 주 먼저)
export const getPastReannounce = (runId: number) =>
  apiFetch<PastText[]>(`/b2/runs/${runId}/report/reannounce/past`);

export const getReannounceOptions = (runId: number) =>
  apiFetch<ReannounceOption[]>(`/b2/runs/${runId}/report/reannounce/options`);

// 섹션 순서와 [이번 주 빼기]로 뺀 섹션 (부적합은 서버가 늘 맨 앞에 두고, 뺄 수 없다).
// 저장 후 보고서를 다시 조립해야 본문·번호가 바뀐다.
export const getSectionOrder = (runId: number) =>
  apiFetch<{ order: SectionId[]; dropped: SectionId[] | null }>(`/b2/runs/${runId}/report/order`);

export const setSectionOrder = (runId: number, order: SectionId[], dropped: SectionId[]) =>
  apiFetch<{ order: SectionId[]; dropped: SectionId[] | null }>(`/b2/runs/${runId}/report/order`, {
    method: "PUT",
    body: JSON.stringify({ order, dropped }),
  });

// [보고서 조립] 전에 섹션별 건수. 내용이 있는 섹션만 키가 있다(내용이 없어 빠지는 섹션은 없음, 이번 주 뺀 섹션은 있음). 저장하지 않는다.
export const getSectionCounts = (runId: number) =>
  apiFetch<{ counts: Partial<Record<SectionId, number>> }>(`/b2/runs/${runId}/report/counts`);

// b1 결과를 지금 쓸 수 있는지 (보고서는 만들지 않는다). blocked면 자료 선별에 '검토 필요'가 남아 있음 (b1 #86).
export const getReportReady = (runId: number) =>
  apiFetch<{ blocked: boolean; message: string | null; built: boolean }>(`/b2/runs/${runId}/report/ready`);
