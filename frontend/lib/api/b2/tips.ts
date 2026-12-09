// B2-07 오늘의 팁 API (KHW)
import { apiFetch } from "../client";
import type { PastText, TipDraft, TipTopics } from "../../types/b2";

export const getTopics = (runId: number) => apiFetch<TipTopics>(`/b2/runs/${runId}/tips/topics`);

// 초안은 저장하지 않는다. 담당자가 다듬어 setTip으로 저장한 글만 섹션 3에 들어간다.
// useAi=false: 화면이 열릴 때 미리 채우는 초안 (AI 비용 없이 규칙 초안)
export const makeTipDraft = (runId: number, topicId: string, useAi = true) =>
  apiFetch<TipDraft>(`/b2/runs/${runId}/tips/draft`, {
    method: "POST",
    body: JSON.stringify({ topic_id: topicId, use_ai: useAi }),
  });

// 'AI활용 주간 검역 정보 만들기' (SAMC 12/10): 올린 자료 요약 초안. 저장하지 않는다.
// data는 base64 (data: 머리 없이). 고객사 이름은 서버가 가리거나 검사해 막는다.
export type UploadFile = { name: string; mime: string; data: string };
export type SummarizeBody = {
  text: string;
  files: UploadFile[];
  source_name: string;
  source_url: string;
  no_customer_ack: boolean; // 사진·스캔 PDF: "고객사 이름이 없는 자료예요" 체크
};
export const summarizeUpload = (runId: number, body: SummarizeBody) =>
  apiFetch<TipDraft>(`/b2/runs/${runId}/tips/summarize`, { method: "POST", body: JSON.stringify(body) });

// [주제 고르기]의 '지난 안내': 예전 주에 저장한 팁 글 (지금 주 제외, 최신 주 먼저)
export const getPastTips = (runId: number) => apiFetch<PastText[]>(`/b2/runs/${runId}/tip/past`);

// topic_id: 보고서에 들어간 팁을 만든 주제 (주제 목록에 '보고서에 들어감' 표시). 직접 쓴 글이면 null
type SavedTip = { tip: string | null; topic_id: string | null };

export const getTip = (runId: number) => apiFetch<SavedTip>(`/b2/runs/${runId}/tip`);

export const setTip = (runId: number, tip: string | null, topicId: string | null = null) =>
  apiFetch<SavedTip>(`/b2/runs/${runId}/tip`, { method: "PUT", body: JSON.stringify({ tip, topic_id: topicId }) });
