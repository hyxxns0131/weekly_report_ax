// 지난 안내 목록 한 줄 이름 (법령 재안내·오늘의 팁 칸 공용, 12/9 KHW)
// 예: "[직접 쓴 글] 첫 줄… · 12월 1주차 · 보냄 12/05" — 보낸 날은 참고로만 (12/8 미팅)
import type { PastText } from "../../../lib/types/b2";

const KIND: Record<PastText["kind"], string> = { law: "", fixed: "[고정 주제] ", week: "[그 주 자료] ", own: "[직접 쓴 글] ", upload: "[AI 요약] " };

export function pastLabel(p: PastText): string {
  const week = p.week_label.replace(/^\d+년\s*/, "");
  const sent = p.sent_on ? `보냄 ${p.sent_on}` : "보내기 전";
  const more = p.weeks > 1 ? ` · ${p.weeks}주에 씀` : "";
  return `${KIND[p.kind]}${p.title} · ${week} · ${sent}${more}`;
}
