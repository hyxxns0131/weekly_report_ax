// b1 화면 타입 (LSH). 공통 모양은 core.ts에서 가져온다.
import type { CustomerMatch, ExtractedInfo, LawChange, RawItem, Selection, Source } from "./core";

export interface CollectResult {
  source: string;
  status: "ok" | "failed" | "manual" | "off";
  items: RawItem[];
  message: string;
}

export interface SourceStatus {
  source: string;
  name: string;
  status: "ok" | "failed" | "manual" | "off" | "waiting";
  count: number;
  message: string;
  at: string | null; // 마지막 수집 시각
  latest_posted_at: string | null; // 이 실행에 들어온 그 출처 원문 중 가장 최근 게시일
}

/** 메일을 만든 뒤 자료가 바뀌었는지 (12/11 KHS, GET /api/core/auto-report/{run_id}/freshness) */
export interface Freshness {
  has_drafts: boolean;
  stale: boolean;
  message: string;
}

export interface ItemRow {
  raw: RawItem;
  selection: Selection | null;
  extracted: ExtractedInfo | null;
}

export interface UploadRequest {
  source: Source;
  kind: "csv" | "text" | "url";
  content: string;
  url?: string | null;
  filename?: string | null;
}

export interface AnalyzeResult {
  total: number;
  relevant: number;
  review_needed: number;
  irrelevant: number;
  matches: number;
  cross_check?: string; // AI 교차검증 결과 한 줄 (12-12, 못 쓰면 그 이유)
}

/** AI 교차검증 (12-12): 고객사 하나에 대한 두 AI 답 비교 (backend cross_check/compare.py) */
export interface CrossCheckVerdict {
  customer_id: string;
  verdict: "agree_related" | "agree_unrelated" | "split" | "failed";
  openai_reason: string;
  claude_reason: string;
  openai_related: boolean | null;
  claude_related: boolean | null;
}

/** 정보 하나의 교차검증 기록 (data/b1_cross_check.json) */
export interface CrossCheckRecord {
  at: string;
  prompt_version: string;
  sent_customers: string[];
  result: {
    item_id: string;
    reasked: boolean;
    target: "agree_target" | "agree_not_target" | "split" | "failed" | "";
    customers: CrossCheckVerdict[];
    errors: string[];
    warnings: string[];
  };
}

/** GET /b1/runs/{id}/cross-check */
export interface CrossCheckLog {
  off_reason: string; // 못 쓰는 이유 (비면 켜짐)
  records: Record<string, CrossCheckRecord>; // item_id → 기록
}

export interface MatchRow extends CustomerMatch {
  customer_name: string;
  item_title: string;
  item_url: string | null;
  keywords: string[]; // 걸린 고객사 키워드, 입력된 글자 그대로 (12-09, 화면 'A사(와인)')
}

/** 법령 카드의 관련 고객사 (12-07, backend law/router.py LawMatchRow). item_id = 법령 id */
export interface LawMatchRow extends CustomerMatch {
  customer_name: string;
  products: string[]; // 이 법령에 걸리는 고객사 품목 키워드 (12-09, 예: 물엿)
}

export interface LawFetchResult {
  window_start: string;
  window_end: string;
  found: number;
  added: number;
  errors: string[];
  failed: boolean; // 법제처 자체가 실패했는지 (출처 줄 '✖ 수집 실패'와 같은 기준, 12-12)
}

export interface SourceSetting {
  id: string;
  name: string;
  enabled: boolean;
  mode: string;
  section: number;
  allowed: string;
}

export interface CustomerSetting {
  customer_id: string;
  display_name: string;
  keywords: { origin_country: string | null; food_type: string; group: string | null }[];
  makers: string[];
  hs_codes: string[];
  manual: boolean; // 설정 화면에서 입력한 화주
  products: string; // 입력한 품목 원문
  persona: string; // "(전기밥솥) 용기 회사" 화면 표시용
  base_id: string | null; // 화면 입력이 덧붙는 계약 고객사 ID
  virtual: boolean; // 시연용 가상 고객사 (화면에 "가상" 스티커)
  domain: CustomerDomain | null; // 보고서용 고객사 등록의 분야
  food_types: string[];
  origins: string[]; // 비면 전 국가
  words: string[]; // 그 밖의 키워드
  // 12-09 계약 고객사: 판단 키워드 = (원본 − excluded) + added
  keywords_edited: boolean; // 원본 키워드에 더하거나 뺀 것이 있음
  added: CustomerSetting["keywords"]; // 담당자가 더한 키워드
  excluded: CustomerSetting["keywords"]; // 판단에서 뺀 원본 키워드
  new_base: CustomerSetting["keywords"]; // 원본에 새로 생겨 담당자 확인 전인 키워드 (판단에는 이미 씀)
}

export type CustomerDomain = "food" | "agri" | "additive" | "container";

export interface ManualCustomerInput {
  display_name: string;
  products: string;
  base_id: string | null; // 계약 고객사를 고르면 그 ID, 새 화주면 null
  domain: CustomerDomain | null;
  food_types: string[];
  origins: string[];
  makers: string[]; // 해외 제조사
  words: string[];
  excluded?: string; // 12-09 계약 고객사만: 뺄 원본 키워드 (줄마다 "프랑스: 과실주")
}

/** 보고서용 고객사 등록 저장 상태 (드라이브 기준, 이 PC 사본) */
export interface CustomerStoreStatus {
  where: "drive" | "local";
  pending: boolean; // 드라이브에 아직 못 올림
  message: string;
  synced_at: string | null; // 마지막으로 드라이브에서 받은(또는 올린) 시각
  file_name: string;
  // 12-12 KHS 요청: 드라이브 연결 상태
  folder_name: string | null; // 폴더 이름 (못 읽으면 null)
  folder_tail: string; // 폴더 ID 끝 4자리
  pending_count: number; // 이 PC에만 있고 드라이브에 못 올린 화주 수
  cause: "" | "no_folder" | "not_found" | "no_permission" | "not_logged_in" | "other";
  cause_text: string;
}

/** [드라이브에서 다시 받기] 결과: 상태 + 다시 판단한 열린 주 수 */
export interface CustomerReloadResult extends CustomerStoreStatus {
  rejudged_runs: number;
}

export type ExtractedPatch = Partial<Omit<ExtractedInfo, "item_id" | "edited_fields">>;

// /collect 데모 뷰: 버튼 하나로 모은 결과 (화면 안에서만 쓴다, 새 API 아님)
export interface OneClickData {
  items: ItemRow[];
  matches: MatchRow[];
  laws: LawChange[];
  lawMatches: LawMatchRow[]; // 법령 → 관련 고객사 (12-08: 법령도 고객사로 메일로 갈지 정한다)
  lawTargets: Record<string, LawTarget>; // 법령 대상 제품·조건 (12-09)
  customers: CustomerSetting[];
  failed: string[];
  sources: SourceStatus[]; // 출처별 수집 상태·업데이트 날짜
}

/** 법령·식약처 공문 요약 (backend b1_select/law/ai_summary.py Summary) */
export interface AiSummary {
  text: string;
  by: "ai" | "excerpt";
  prompt_version: string | null;
  unverified_numbers: string[];
  src: string;
  target_scope: "named" | "all" | "unclear";
  target_products: string;
  target_evidence: string;
  conditions: string;
}

/** 법령 대상 제품·조건 (backend b1_select/law/targets.py LawTarget). 담당자 수정본 → AI 초안 */
export interface LawTarget {
  law_id: string;
  products: string;
  conditions: string;
  scope: "named" | "all" | "unclear";
  evidence: string;
  source: "staff" | "ai" | "none"; // none = 아직 요약 전
  unclear: boolean; // 대상 제품 확인 필요 (관련 고객사가 있으면 법령이 검토 필요)
  ai_products: string;
  ai_conditions: string;
  edited_by: string | null;
  edited_at: string | null;
}
