// b2 화면 타입 (KHW).
import type { EvalResult, Label, WeeklyReport } from "./core";

// B2-06 검증 (backend b2_mail/evaluate/golden.py·metrics.py와 같게)
export interface GoldenInfo {
  id: string;
  week_label: string;
  period_start: string;
  period_end: string;
  virtual: boolean; // 가상 정답 자료
  item_count: number;
}

export interface ItemVerdict {
  ref: string;
  product: string;
  matched: string | null; // 짝지은 우리 항목 이름
  our_label: Label | null;
  golden_customers: string[];
  our_customers: string[];
  verdict: string; // 일치 / 일부 누락 / 불필요 항목 포함 / 전부 누락 / 공통 안내
  tags: string[];
}

export interface FieldScore {
  field: string;
  tp: number;
  fp: number;
  fn: number;
}

// 검증 실행 응답. items·extraction은 저장 칸이 없어 실행 직후에만 있다.
export interface EvalOut extends EvalResult {
  items: ItemVerdict[];
  extraction: FieldScore[];
  extract_precision: number | null;
  extract_recall: number | null;
}

export interface ReportOut {
  report: WeeklyReport;
  text: string; // 메일로 나가는 본문만
  review_needed: number;
  customer_names: Record<string, string>;
  check: string; // 화면 전용 확인 목록 (메일 초안에 넣지 않음). 없으면 ""
  section_order: SectionId[]; // 이번 조립에 쓴 섹션 순서 (빠진 섹션 포함)
  section_counts: Partial<Record<SectionId, number>>; // 내용이 있는 섹션만 (값 = 건수, 이번 주 뺀 섹션도 있음)
  section_dropped: SectionId[]; // [이번 주 빼기]로 뺀 섹션 (12/8 미팅, 이 주에만)
}

// 보고서 섹션 상자 4개 (backend/config/b2/report.json section_names와 같게)
export type SectionId = "unfit" | "inspection" | "law" | "tip";

export interface DraftHistoryRow {
  edited_by: string;
  edited_at: string;
  body: string;
}

// B2-07 오늘의 팁 (backend/app/b2_mail/tips/)
export interface TipTopic {
  id: string;
  title: string;
  kind: "fixed" | "week"; // 고정 주제 / 이번 주 자료에서 만든 주제
  guide: string;
  basis: string[]; // 근거·출처 줄 + 링크 (설정·원문 값, AI가 쓰지 않음)
  facts: string[];
}

export interface TipTopics {
  topics: TipTopic[];
  suggested_id: string | null; // 미리 골라 둘 주제: 고정 주제를 주마다 돌아가며 (12/5), 고정 주제가 없을 때만 이번 주 주제
  week_error: string | null; // b1 결과를 못 읽으면 고정 주제만
}

export interface TipDraft {
  topic_id: string;
  text: string;
  by_ai: boolean;
  prompt_version: string | null;
  warnings: string[];
}

export interface SendInfo {
  mail_send_enabled: boolean;
  staff_to_count: number; // 담당자용 받는 사람 수 (주소는 화면에 오지 않는다)
  body_format: string; // "html" | "text"
}

// B2-08 담당자용 요약 메일 드라이브 저장 기록 (backend b2_mail/send/archive.py와 같게, 12/10 SAMC)
export interface ArchiveRecord {
  name: string | null;
  link: string | null;
  archived_at: string | null;
  archived_by: string | null;
  error: string | null; // 마지막 시도가 실패했을 때만
}

export interface ArchiveState {
  folder_set: boolean; // 보관 폴더 ID가 있는지 (값은 화면에 오지 않는다)
  folder_name: string | null; // 이 주 폴더 이름 ('월~마감일 주간 검역 보고')
  file_name: string | null; // '2026년 12월 2주차 담당자용 요약 메일' (구글 문서)
  staff: ArchiveRecord | null;
}

// 프로그램 안 이력 한 줄: 주마다 담당자용 요약 메일 하나
export interface ArchiveHistoryItem {
  run_id: number;
  week_label: string;
  shown_start: string;
  shown_end: string;
  closed_at: string | null;
  closed_by: string | null;
  draft_id: number | null;
  subject: string | null;
  status: string | null; // draft | approved | sent
  archive: ArchiveRecord | null;
}

// 재안내 칸 고르기 목록 한 줄 (b1 #96 재안내 허용 법령 → b2 메일 양식 글)
// 지난 안내 불러오기 한 줄 (B2-01·07, 12/8 미팅 "지난 안내는 기간 제한 없이 다시 쓰기")
export interface PastText {
  run_id: number; // 이 글을 마지막으로 쓴 주
  week_label: string; // "2026년 12월 1주차"
  title: string; // 법령명들 또는 팁 주제·첫 줄
  text: string; // 글상자에 넣을 글
  kind: "law" | "fixed" | "week" | "own" | "upload"; // 법령 재안내 / 팁: 고정 주제·이번 주 자료·직접 쓴 글·AI 요약(올린 자료)
  topic_id: string | null;
  sent_on: string | null; // 그 주 메일을 보낸 날 "12/05" (참고용)
  weeks: number; // 같은 글을 쓴 주 수
}

export interface ReannounceOption {
  law_id: string;
  title: string; // 고르기 목록 이름
  text: string; // 재안내 칸에 넣을 글 (조문 원문 없음)
  articles: string | null; // 조문 원문: [원문 보기] 전용, 메일에 넣지 않는다
  ai_used: boolean; // 확인한 요지가 없어 AI 발췌를 씀 → "확인 필요" 경고
  source_url: string | null;
  promulgated_at?: string | null; // 고르기 목록에 붙이는 공포·고시일 (12/10)
  effective_at?: string | null; // 시행일
}
