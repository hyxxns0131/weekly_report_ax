// b2 화면 타입 (KHW).
import type { WeeklyReport } from "./core";

export interface ReportOut {
  report: WeeklyReport;
  text: string; // 메일로 나가는 본문만
  review_needed: number;
  customer_names: Record<string, string>;
  check: string; // 화면 전용 확인 목록 (메일 초안에 넣지 않음). 없으면 ""
}

export interface DraftHistoryRow {
  edited_by: string;
  edited_at: string;
  body: string;
}

export interface TipTopic {
  id: string;
  title: string;
  basis: string;
  draft: string;
}

export interface SendInfo {
  mail_send_enabled: boolean;
  staff_to_count: number; // 담당자용 받는 사람 수 (주소는 화면에 오지 않는다)
  body_format: string; // "html" | "text"
}

// B2-08 드라이브 보관 기록 (backend b2_mail/send/archive.py와 같게)
export interface ArchiveRecord {
  name: string | null;
  link: string | null;
  archived_at: string | null;
  archived_by: string | null;
  error: string | null; // 마지막 시도가 실패했을 때만
}

export interface ArchiveState {
  folder_set: boolean; // 보관 폴더 ID가 있는지 (값은 화면에 오지 않는다)
  folder_name: string | null;
  report_confirmed: boolean;
  report: ArchiveRecord | null;
  drafts: Record<string, ArchiveRecord>; // 초안 ID → 기록
}
