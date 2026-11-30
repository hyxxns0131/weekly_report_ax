// B2-06 화면 공용 계산·표기 (KHW)
import type { Tone } from "../../../components/ui/tokens";

export const fmt = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toFixed(2));

/** F1: 정밀도와 재현율의 조화평균. 둘 중 하나라도 없으면 계산하지 않는다. */
export function f1(p: number | null | undefined, r: number | null | undefined): number | null {
  if (p === null || p === undefined || r === null || r === undefined) return null;
  return p + r === 0 ? 0 : (2 * p * r) / (p + r);
}

/** "항목 이름 [태그1, 태그2]" → 이름과 태그로 나눈다 (저장된 누락·과다 목록 형식). */
export function splitTags(line: string): { text: string; tags: string[] } {
  const m = line.match(/^(.*) \[([^\]]*)\]$/);
  if (!m) return { text: line, tags: [] };
  return { text: m[1], tags: m[2].split(", ").filter(Boolean) };
}

export function verdictTone(v: string): Tone {
  if (v === "일치") return "success";
  if (v.startsWith("공통")) return "muted";
  if (v === "전부 누락") return "danger";
  return "warning";
}

export function overlaps(aStart: string, aEnd: string, bStart: string, bEnd: string): boolean {
  return aStart <= bEnd && bStart <= aEnd; // YYYY-MM-DD 글자 비교 = 날짜 비교
}
