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
  category: string; // 분야 (12/10 KHW: 신고·서류 / 검사 / 표시·성분 / 영업·기타 + 담당자가 만든 분야)
  kind: string; // 늘 "fixed" ('이번 주 자료에서' 주제는 12/10 지움)
  custom: boolean; // 담당자가 화면에서 추가한 주제 (고치기·지우기 가능)
  guide: string;
  basis: string[]; // 근거·출처 줄 + 링크 (설정·담당자 값, AI가 쓰지 않음)
  facts: string[];
  basis_changed_on: string | null; // 근거(법령·기준)가 바뀐 날 "YYYY-MM-DD". 이 날 전 지난 글에 경고
}

export interface TipTopics {
  topics: TipTopic[];
  categories: string[]; // 분야 순서
  suggested_id: string | null; // 미리 골라 둘 주제: 고정 주제를 주마다 돌아가며 (12/5)
}

// [+ 주제 추가]·[고치기] 창 값. 기본 주제는 basis_changed_on만 바뀐다.
export interface TipTopicInput {
  title: string;
  category: string;
  guide: string;
  links: string[]; // 근거 줄 ("자료 이름 https://…"), 1개 이상 링크 필요
  basis_changed_on: string | null;
}

/** 팁 재료로 고르는 이번 주 게시판 글 (GET /b2/runs/{id}/tips/board, 12/12) */
export interface BoardPost {
  item_id: string;
  source: string;
  source_name: string; // 예: 정보마루 관련법령·정책소식
  title: string;
  body: string;
  posted_at: string | null;
  url: string | null;
}
export interface BoardPosts {
  items: BoardPost[];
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
export interface PastTips {
  items: PastText[];
  warn: string; // 기준이 바뀌기 전 글에 붙이는 경고 문구
}

export interface PastText {
  run_id: number | null; // 이 글을 마지막으로 쓴 주 (과거 메일에서 넣은 팁은 null)
  week_label: string; // "2026년 12월 1주차"
  title: string; // 법령명들 또는 팁 주제·첫 줄
  text: string; // 글상자에 넣을 글
  kind: "law" | "fixed" | "other" | "own" | "upload"; // 법령 재안내 / 팁: 고정 주제·지금은 없는 주제·직접 쓴 글·AI 요약(올린 자료)
  topic_id: string | null;
  sent_on: string | null; // 그 주 메일을 보낸 날 "12/05" (참고용)
  weeks: number; // 같은 글을 쓴 주 수
  written_on: string | null; // 쓴 날 (그 주 마감 금요일, 과거 메일은 발송일)
  // 아래는 '지난 팁 불러오기'만 채운다 (법령 재안내는 기본값)
  key: string; // 목록 키 ("run:12", "mail:3")
  group: string; // 묶음 (분야 · 예전 주제 · 직접 쓴 글)
  from_mail: boolean; // 과거 메일 10통에서 넣은 글
  mail_week: string | null; // 과거 메일 제목 주차 "8월 1주차"
  older: boolean; // 같은 주제의 더 최근 글이 있음 → "예전 글"
  basis_changed: boolean; // 그 주제의 '기준 바뀐 날짜'보다 먼저 쓴 글 → 경고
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
  // b1 재안내 후보가 붙여 주는 정보 (#165, 12/11). 화면 표시용, 메일에는 안 들어간다
  when?: string | null; // "곧 시행" · "이미 시행" · "시행일 확인 필요"
  last_announced?: string | null; // 마지막으로 안내한 주차
  how?: string | null; // "새 법령" · "재안내" · "과거 메일"
}
