// B2-07 오늘의 팁 API (KHW)
import { apiFetch } from "../client";
import type { BoardPosts, PastTips, TipDraft, TipTopic, TipTopicInput, TipTopics } from "../../types/b2";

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

// [이번 주 게시판 글에서 고르기] (12/12 KHW): 자료 선별에서 '관련'으로 정한 정책소식·뉴스레터 글.
// 검토 필요가 남아 있으면 409(b1 문구 그대로)
export const getBoardPosts = (runId: number) => apiFetch<BoardPosts>(`/b2/runs/${runId}/tips/board`);

// [지난 팁 불러오기]: 예전 주에 저장한 팁 글 + 과거 메일 10통의 팁 글 (분야 → 주제 순, 같은 주제는 최신 글 먼저)
export const getPastTips = (runId: number) => apiFetch<PastTips>(`/b2/runs/${runId}/tip/past`);

// 주제 추가·고치기·지우기 (12/10 KHW). 이 PC(data/b2_tip_topics.json)에 저장된다.
export const addTipTopic = (body: TipTopicInput) =>
  apiFetch<TipTopic>(`/b2/tips/topics`, { method: "POST", body: JSON.stringify(body) });
export const editTipTopic = (id: string, body: TipTopicInput) =>
  apiFetch<TipTopic>(`/b2/tips/topics/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(body) });
export const deleteTipTopic = (id: string) =>
  apiFetch<void>(`/b2/tips/topics/${encodeURIComponent(id)}`, { method: "DELETE" });

// topic_id: 보고서에 들어간 팁을 만든 주제 (주제 목록에 '보고서에 들어감' 표시). 직접 쓴 글이면 null
type SavedTip = { tip: string | null; topic_id: string | null };

export const getTip = (runId: number) => apiFetch<SavedTip>(`/b2/runs/${runId}/tip`);

export const setTip = (runId: number, tip: string | null, topicId: string | null = null) =>
  apiFetch<SavedTip>(`/b2/runs/${runId}/tip`, { method: "PUT", body: JSON.stringify({ tip, topic_id: topicId }) });
