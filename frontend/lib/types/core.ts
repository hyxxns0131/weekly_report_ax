// 공통 타입 (KHS). backend/app/core/schema.py와 같은 모양으로 유지한다.

export type Source =
  | "impfood_unfit"
  | "impfood_inspection"
  | "impfood_law_policy"
  | "mfds_notice"
  | "gyeongin_newsletter"
  | "law_api"
  | "gmail_inbox"
  | "manual";
export type Label = "relevant" | "irrelevant" | "review_needed";
export type Category = "unfit" | "inspection_order" | "law_change" | "policy_news" | "other";
export type MatchRule = "maker" | "hs_code" | "origin_food_type" | "food_type_parent" | "food_type_only";
export type Confidence = "high" | "medium";
export type Crosscheck = "match" | "api_only" | "notice_only" | "not_checked";
export type ReportStatus = "draft" | "confirmed";
export type MailKind = "staff_summary" | "customer";
export type MailStatus = "draft" | "approved" | "sent";

export interface RawItem {
  id: string;
  run_id: number;
  source: Source;
  title: string;
  body: string;
  posted_at: string | null;
  url: string | null;
  collected_at: string;
}

export interface Selection {
  item_id: string;
  ai_label: Label;
  final_label: Label | null;
  ai_category: Category;
  final_category: Category | null;
  ai_reason: string;
  evidence_quote: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
}

export interface ExtractedInfo {
  item_id: string;
  product_name_ko: string | null;
  product_name_en: string | null;
  food_type_raw: string | null;
  food_type_std: string | null;
  origin_country: string | null;
  export_country: string | null;
  maker: string | null;
  hs_code: string | null;
  violation: string | null;
  action: string | null;
  office: string | null;
  period_start: string | null;
  period_end: string | null;
  edited_fields: string[];
}

export interface CustomerMatch {
  item_id: string;
  customer_id: string;
  ai_matched: boolean;
  final_matched: boolean | null;
  rule: MatchRule;
  confidence: Confidence;
  reason: string;
}

export interface LawChange {
  id: string;
  law_name: string | null;
  kind: string | null;
  change_type: string | null;
  number: string | null;
  promulgated_at: string | null;
  effective_at: string | null;
  articles: string | null;
  ai_summary: string | null;
  final_summary: string | null;
  source_url: string | null;
  crosscheck: Crosscheck;
  crosscheck_note: string;
  related_food_types: string[];
}

export interface SelectedItem {
  raw: RawItem;
  selection: Selection;
  extracted: ExtractedInfo | null;
  matches: CustomerMatch[];
}

export interface WeeklySelection {
  run_id: number;
  period_start: string;
  period_end: string;
  week_label: string;
  items: SelectedItem[];
  law_changes: LawChange[];
}

export interface WeeklyReport {
  run_id: number;
  period_start: string;
  period_end: string;
  week_label: string;
  section1_items: SelectedItem[];
  section2_items: LawChange[];
  section3_tip: string | null;
  status: ReportStatus;
}

export interface MailDraft {
  id: number;
  run_id: number;
  kind: MailKind;
  customer_id: string | null;
  subject: string;
  ai_body: string;
  final_body: string | null;
  warnings: string[];
  status: MailStatus;
  approved_by: string | null;
  approved_at: string | null;
  sent_at: string | null;
  gmail_draft_id: string | null;
  gmail_message_id: string | null;
}

export interface EvalResult {
  run_id: number;
  golden_week: string;
  selection_recall: number | null;
  selection_precision: number | null;
  match_recall: number | null;
  match_precision: number | null;
  review_needed_ratio: number | null;
  missed_items: string[];
  extra_items: string[];
  wrong_matches: string[];
  elapsed_sec: number | null;
}

// ── core API 응답 ──
export interface Health {
  status: string;
  llm_enabled: boolean;
  login_configured: boolean;
}

export interface LoginResponse {
  token: string;
  username: string;
  expires_at: number;
  notice?: string | null; // 구글 로그인에서 일부 권한을 끈 경우 등 안내
}

/** 로그인 화면에 보일 방법 (12/10 SAMC 6번: 구글 계정 로그인이 기본, 관리자는 비상용) */
export interface LoginOptions {
  google: boolean;
  admin: boolean;
}

export interface Me {
  username: string;
}

export interface Run {
  id: number;
  reference_date: string;
  /** 수집 기간 (지난 마감일 다음 날 ~ 마감일. 12/7~12/9는 토~금, 옛 실행은 월~일로 저장됨) */
  period_start: string;
  period_end: string;
  week_label: string;
  /** 표기 기간 월~마감일 (서버 core/period.py가 계산, 금요일 공휴일이면 목요일). 화면은 따로 계산하지 않는다 */
  shown_start: string;
  shown_end: string;
  created_by: string | null;
  created_at: string;
  /** 주차 마감 (12/7). 마감 전이면 null. 옛 서버면 칸이 없다 */
  closed_by?: string | null;
  closed_at?: string | null;
}

// 주차 마감 체크리스트 (C-06, 12/7). backend/app/core/runs/close.py와 같은 모양.
// 그 주에 보낼 메일 하나씩 (담당자용 먼저, 안내 대상에서 빠진 고객사는 없음).
export interface CloseMail {
  draft_id: number;
  kind: string; // "staff_summary" | "customer"
  customer_id: string | null;
  status: string; // "draft" | "approved" | "sent"
  sent: boolean;
}

export interface CloseCheck {
  run_id: number;
  closed: boolean;
  mails: CloseMail[];
  /** 담당자용 메일이 있고 모두 보냈는지 */
  ready: boolean;
  /** 마감할 수 없는 까닭 */
  note: string;
}

// 현황·단계 바 (C-06). backend/app/core/runs/service.py와 같은 모양.
export type StepGroup = "b1" | "b2";
export type StepState = "waiting" | "current" | "done";
// StatusBadge 글자 (○ 대기 ● 진행·확인 중 ✔ 완료 ✖ 실패, DESIGN.md 3-1)
export type StageState = "waiting" | "in_progress" | "done" | "failed";

export interface StepStatus {
  key: string;
  group: StepGroup;
  name: string;
  state: StepState;
  done: boolean;
  note: string;
}

export interface RunCounts {
  raw_items: number;
  collect_failed: number;
  selected: number;
  review_needed: number;
  relevant: number;
  extracted: number;
  empty_fields: number;
  matches: number;
  unfit: number; // 이번 주 한눈에 (12/6): 메일에 들어가는 '관련' 부적합 건수
  inspection: number; // '관련' 통관단계 검사지시 건수
  customers: number; // 관련 고객사 수
  laws: number;
  laws_in?: number; // 12/8: 보고 기간 안에 시행된 법령 개정
  laws_out?: number; // 12/8: 기간 밖 = 재안내 후보
  law_mismatch: number;
  report_done: boolean;
  drafts: number;
  draft_warnings: number;
  approval_waiting: number;
  approved: number;
  sent: number;
  evaluated: boolean;
}

/** 현황 화면 할 일의 메일 하나 (backend local_db.RunMail). 본문·제목은 없다. */
export interface RunMail {
  id: number;
  kind: string; // "staff_summary" | "customer"
  customer_id: string | null;
  status: string;
  warnings: number;
  /** 안내 대상에서 빠진 고객사 초안 (12/7) */
  dropped?: boolean;
}

export interface Todo {
  key: string;
  text: string;
  count: number;
  href: string;
  group: StepGroup;
  mails: RunMail[]; // 메일 할 일이면 어느 메일인지 (12/6)
}

export interface RunStatus {
  run: Run;
  counts: RunCounts;
  steps: StepStatus[];
  current: Record<StepGroup, string | null>;
  materials_ready: boolean;
  todos: Todo[];
}

// 알림 — 이번 주 바뀐 점 (C-06, DESIGN.md 3-2). backend/app/core/runs/notices.py와 같은 모양.
export type NoticeKind = "law_change" | "inspection_order";
export type NoticeAction = "read" | "dismiss";

export interface Notice {
  id: string;
  kind: NoticeKind;
  title: string;
  summary: string | null;
  summary_is_ai: boolean;
  crosscheck: Crosscheck | null;
  effective_at: string | null;
  food_types: string[];
  customers: string[];
  source: string | null;
  url: string | null;
  read_by: string | null;
  read_at: string | null;
}

export interface NoticeList {
  items: Notice[];
  unread: number;
  total: number;
}

// AI 연결 상태 (C-02). backend/app/core/llm.py와 같은 모양. 키 값은 오지 않는다.
export type AiProvider = "openai" | "claude";
export type AiState = "off" | "no_key" | "no_model" | "ready" | "ok" | "error";

export interface AiTest {
  ok: boolean;
  message: string;
  provider: AiProvider;
  model: string;
  checked_at: string;
  elapsed_ms: number;
  available_models: string[];
}

export interface AiStatus {
  enabled: boolean;
  provider: AiProvider;
  provider_label: string;
  model: string;
  key_set: boolean;
  state: AiState;
  state_label: string;
  models: string[];
  providers: AiProvider[];
  last_test: AiTest | null;
}

// 연결 설정 (C-01). 키·토큰 값은 오지 않는다.
export type ConnId = "ai" | "supabase_read" | "supabase_write" | "google_drive" | "gmail" | "law_api" | "data_go_kr";
export type ConnState = "off" | "no_key" | "ready" | "ok" | "error";

export interface ConnTest {
  ok: boolean;
  message: string;
  checked_at: string;
  elapsed_ms: number;
}

export interface ConnStatus {
  id: ConnId;
  name: string;
  usage: string;
  env_names: string[];
  configured: boolean;
  state: ConnState;
  state_label: string;
  hint: string;
  last_test: ConnTest | null;
}

// 마감일과 공휴일 (C-06, 12/10 KHW). 이번 주 현황 마감 칸.
export interface Holiday {
  date: string;
  name: string;
  manual: boolean; // 담당자가 직접 넣은 날
}

/** ok: 공휴일 달력 받음 / failed: 공공데이터포털 연결 실패 / empty: 그해 공휴일이 아직 안 올라옴 */
export type CalendarState = "ok" | "failed" | "empty";

export interface Deadline {
  run_id: number;
  shown_start: string; // 부적합일자 시작 (첫 평일)
  shown_end: string; // 마감일 (마지막 평일)
  calendar: CalendarState;
  calendar_year: number;
  week_holidays: Holiday[]; // 이 주(월~금) 공휴일
  manual_days: Holiday[]; // 직접 넣은 공휴일 전체
  default_end: string; // 자동 마감일 (공휴일로 계산한 마지막 평일)
  picked: boolean; // 담당자가 마감일을 직접 골랐는지 (12-11)
  closed: boolean; // 마감한 주 (마감일을 바꿀 수 없음)
}

// 보고서 자동 생성 (KHS, 12/10). backend/app/core/auto_report/service.py와 같은 모양.
export type AutoStepState = "wait" | "running" | "done" | "skipped" | "failed";
export interface AutoStep {
  id: string;
  name: string;
  state: AutoStepState;
  message: string;
}
export interface AutoJob {
  run_id: number | null;
  week_label: string;
  state: "idle" | "running" | "done" | "failed" | "needs_review";
  started_at: string | null;
  finished_at: string | null;
  started_by: string | null;
  message: string;
  steps: AutoStep[];
  reannounce_auto: boolean;
  reannounce_by_ai: boolean;
  reannounce_reason: string;
  tip_auto: boolean;
  tip_title: string;
}
export interface AutoStatus {
  job: AutoJob;
  run_id: number | null;
  week_label: string;
  deadline: string;
  before_cutoff: boolean;
  closed: boolean;
}
export interface AutoGmailItem {
  draft_id: number;
  subject: string;
  result: "saved" | "skipped" | "failed";
  message: string;
  warnings: string[]; // 넣을 때 확인한 것으로 본 경고 (12/10)
}
export interface AutoGmailOut {
  saved: number;
  skipped: number;
  failed: number;
  items: AutoGmailItem[];
  law_log: string; // 누가 어느 법령을 받았는지 Supabase 기록 결과 (12/11)
}
// 메일을 만든 뒤 자료가 바뀌었는지 (12/11, 2·4번 탭 공용)
export interface Freshness {
  has_drafts: boolean;
  stale: boolean;
  message: string;
  blocked?: boolean; // 자료 선별에 정할 것이 남아 다시 만들 수 없음 (12/12)
}
// [AI가 고른 재안내] (12/11). b1 재안내 후보(안내한 법령, 시행 ±6개월) + 고객사마다 AI가 넣은 결과
export type ReannounceWhen = "곧 시행" | "이미 시행"; // 시행일 없는 법령은 후보에서 뺀다
export interface ReannounceRow {
  law_id: string;
  title: string;
  effective_at: string | null;
  when: ReannounceWhen;
  last_announced: string;
  customers: string[]; // AI가 이 법령을 넣은 고객사(가명 ID)
  included: boolean; // 재안내 글(담당자용 요약)에 들어감. 고객사가 비어도 들어갈 수 있다
}
export interface ReannounceView {
  run_id: number;
  items: ReannounceRow[];
  has_new_law: boolean;
  staff_text: boolean; // 보고서·메일 탭에서 담당자가 쓴 재안내 글을 쓰는 중
}

// PC끼리 작업 공유 (core/sync, 12/12 HS)
export interface SyncStatus {
  enabled: boolean;
  message: string;
  last_ok_at: string | null;
  last_error: string | null;
  pushed: number;
  pulled: number;
  version: number;
}
