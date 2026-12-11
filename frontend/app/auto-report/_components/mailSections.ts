// 메일 본문에서 섹션마다 몇 건이 들어갔는지 센다 (12/11 HS: 위 1~4 칸은 고른 메일 기준).
// 담당자용과 고객사 메일은 들어가는 내용이 달라서(예: 법령은 담당자용엔 모두, A사엔 A사가 받는 것만)
// 메일 본문 그대로 센다. 섹션 제목은 backend/config/b2/report.json section_names와 같다.
import type { SectionId } from "../../../lib/types/b2";

export const SECTION_NAMES: Record<SectionId, string> = {
  unfit: "수입식품 부적합 내역",
  inspection: "통관단계 검사지시 안내",
  law: "주간 법령 개정 소식",
  tip: "주간 검역 정보 안내",
};

const IDS = Object.keys(SECTION_NAMES) as SectionId[];

function headOf(line: string): SectionId | null {
  const m = /^\s*\d+\.\s+(.+)$/.exec(line);
  if (!m) return null;
  return IDS.find((sid) => m[1].startsWith(SECTION_NAMES[sid])) ?? null;
}

/** 본문에 있는 섹션만 {섹션: 건수}. 섹션이 없으면 그 키가 없다. 건수를 셀 수 없으면 0. */
export function countSections(body: string): Partial<Record<SectionId, number>> {
  const out: Partial<Record<SectionId, number>> = {};
  let cur: SectionId | null = null;
  let pipes = 0; // 부적합 표 줄 수 (머리줄·구분선 포함)
  let seps = 0; // 표 구분선(|---|) 수 = 표 개수 → 머리줄 수
  for (const line of body.split(/\r?\n/)) {
    const sid = headOf(line);
    if (sid) {
      cur = sid;
      out[sid] = sid === "tip" ? 1 : 0;
      continue;
    }
    if (!cur) continue;
    const s = line.trim();
    if (cur === "unfit") {
      // 표마다 머리줄 1줄 + 구분선 1줄, 나머지가 건
      if (s.startsWith("|")) {
        pipes += 1;
        if (/^\|[\s\-|:]+\|$/.test(s)) seps += 1;
        out.unfit = Math.max(0, pipes - 2 * seps);
      }
    } else if (cur === "inspection" || cur === "law") {
      if (/^#\s/.test(s)) out[cur] = (out[cur] ?? 0) + 1;
    }
  }
  return out;
}
