"use client";
// 법령 개정·식약처 공문 요약 칸 (LSH, /collect ② 확인·수정 · B1-13, 12-03).
// 위: 🤖 AI 요약(담당자 확인 전) → 아래: [원문 펼치기] + 원문 링크. 요약은 backend law/ai_summary.py.
import { useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import type { AiSummary } from "../../../lib/types/b1";

const TEXT = {
  ai: "🤖 AI 요약 · 담당자 확인 전",
  excerpt: "📄 원문 발췌 (AI 요약 없음)",
  staff: "✏️ 담당자가 고친 요지",
  making: "AI 요약 만드는 중…",
  numbers: (ns: string[]) => `⚠ 원문에서 찾지 못한 숫자: ${ns.join(", ")} · 원문과 대조해 주세요`,
  original: "원문 펼치기",
  open: "원문 보기 ↗",
  noOriginal: "원문 내용 없음",
  // compact(법령 카드, 12-08 B6): 짧은 머리말 + 3줄까지
  aiShort: "🤖 확인 전",
  staffShort: "✏️ 담당자 요지",
  more: "더보기 ▾",
  less: "접기 ▴",
};
const CLAMP_LINES = 3;
const NL = "\n";

const TAG = /<[^>]*>/g;
const BLANKS = /\n\s*\n+/g;

/** 법제처 조문에 섞인 HTML 태그·빈 줄 정리 (backend result.clean_articles와 같은 규칙) */
export function plainText(text: string | null | undefined): string {
  return (text ?? "").replace(TAG, "").replace(BLANKS, "\n").trim();
}

export function AiSummaryBox({
  summary,
  staffText,
  making,
  original,
  url,
  compact = false,
}: {
  summary: AiSummary | undefined;
  staffText?: string | null; // 담당자가 고친 요지(final_summary)가 있으면 그것을 먼저
  making: boolean;
  original: string;
  url: string | null;
  compact?: boolean;
}) {
  const [full, setFull] = useState(false);
  const head = staffText
    ? compact ? TEXT.staffShort : TEXT.staff
    : summary?.by === "ai" ? (compact ? TEXT.aiShort : TEXT.ai) : summary ? TEXT.excerpt : null;
  const body = staffText ?? summary?.text ?? null;
  const tone = staffText ? color.warning : summary?.by === "ai" ? color.info : color.muted;
  return (
    <div style={{ display: "grid", gap: space.xs }}>
      {body ? (
        <div style={{ borderLeft: `3px solid ${tone}`, paddingLeft: space.sm }}>
          <small style={{ color: tone, fontWeight: 700 }}>{head}</small>
          <div
            style={{
              fontSize: 13,
              whiteSpace: "pre-wrap",
              wordBreak: "break-word",
              ...(compact && !full
                ? { display: "-webkit-box", WebkitLineClamp: CLAMP_LINES, WebkitBoxOrient: "vertical" as const, overflow: "hidden" }
                : {}),
            }}
          >
            {body}
          </div>
          {compact && body.split(NL).length + body.length / 80 > CLAMP_LINES && (
            <button type="button" onClick={() => setFull((v) => !v)} style={{ all: "unset", cursor: "pointer", fontSize: 12, color: color.primary }}>
              {full ? TEXT.less : TEXT.more}
            </button>
          )}
          {!staffText && summary && summary.unverified_numbers.length > 0 && (
            <small style={{ color: color.danger }}>{TEXT.numbers(summary.unverified_numbers)}</small>
          )}
        </div>
      ) : (
        making && <small style={{ color: color.muted }}>{TEXT.making}</small>
      )}
      <details>
        <summary style={{ cursor: "pointer", fontSize: 12, color: color.muted }}>
          {TEXT.original}
          {url && (
            <a href={url} target="_blank" rel="noreferrer" style={{ marginLeft: space.sm }} onClick={(e) => e.stopPropagation()}>
              {TEXT.open}
            </a>
          )}
        </summary>
        <small style={{ whiteSpace: "pre-wrap", display: "block", maxHeight: 240, overflow: "auto", marginTop: 4 }}>
          {plainText(original) || TEXT.noOriginal}
        </small>
      </details>
    </div>
  );
}
