// 고객사 카드 하나 (LSH, /collect 보드). 이번 주 그 고객사 관련 항목 + 이미 만들어진 메일 초안 보기.
// 초안 만들기는 보드에서 하지 않는다. 고치기는 /drafts에서.
import Link from "next/link";
import { color } from "../../../components/ui/tokens";
import type { CustomerSetting } from "../../../lib/types/b1";
import type { MailDraft } from "../../../lib/types/core";
import { BoardCard, CARD_HEIGHT, InnerBox, VirtualBadge } from "./BoardCard";
import { HelpTip } from "./HelpTip";
import type { Line } from "./OneClickResult";
import { WhyLine } from "./WhyLine";

const TEXT = {
  tag: "고객사",
  waiting: "위에서 [이번 주 자동 수집·분석]을 먼저 눌러 주세요.",
  none: "이번 주 관련 항목 없음",
  making: "초안 만드는 중…",
  edit: "보고서·메일 화면에서 고치기 →",
  noDraft: "초안 없음",
  ai: "AI 초안 · 담당자 확인 전",
  edited: "담당자 수정본 있음",
  warnings: "경고 있음 · 고치기 화면에서 확인",
  help: (name: string) => [
    `${name} 관련 항목만 모았습니다.`,
    "이름 옆 글은 검역 이력·키워드로 만든 대표 제품군입니다.",
    "줄마다 색 칸이 근거입니다: 초록 ✔ = 관련(규칙 일치), 주황 △ = 검토 필요(비슷하지만 확인 필요).",
    "🌏 원산지 · 📦/🧪 식품유형·재질 · 🏭 제조사 칩 중 근거가 된 것만 색이 칠해집니다.",
  ],
  summary: (sure: number, review: number) => `이번 주 ${sure + review}건 · 관련 ${sure} · 검토 필요 ${review}`,
};

export type DraftState =
  | { kind: "none" }
  | { kind: "busy" }
  | { kind: "error"; message: string }
  | { kind: "ok"; draft: MailDraft };

export function CustomerCard({
  customer,
  lines,
  ready,
  draft,
}: {
  customer: CustomerSetting;
  lines: Line[];
  ready: boolean;
  draft: DraftState;
}) {
  const id = customer.customer_id;
  const sure = lines.filter((l) => l.customers.some((c) => c.id === id && c.sure)).length;
  const busy = draft.kind === "busy";
  const has = draft.kind === "ok";
  const footer =
    draft.kind === "ok"
      ? [draft.draft.final_body ? TEXT.edited : TEXT.ai, draft.draft.warnings.length > 0 ? TEXT.warnings : ""]
          .filter(Boolean)
          .join(" · ")
      : busy
        ? TEXT.making
        : TEXT.noDraft;

  return (
    <BoardCard
      tag={TEXT.tag}
      icon="🏢"
      title={customer.display_name}
      subtitle={customer.persona}
      badge={customer.virtual ? <VirtualBadge /> : undefined}
      help={<HelpTip lines={TEXT.help(customer.display_name)} />}
      footer={footer}
      style={{ minHeight: CARD_HEIGHT }}
    >
      {!ready && <p style={{ margin: 0, color: color.muted }}><small>{TEXT.waiting}</small></p>}
      {ready && lines.length === 0 && <p style={{ margin: 0, color: color.muted }}><small>{TEXT.none}</small></p>}
      {ready && lines.length > 0 && (
        <>
          <small style={{ color: color.muted }}>{TEXT.summary(sure, lines.length - sure)}</small>
          <InnerBox style={{ maxHeight: 360, overflowY: "auto", paddingTop: 0, paddingBottom: 0 }}>
            {lines.map((l) => (
              <WhyLine key={l.key} line={l} customer={customer} />
            ))}
          </InnerBox>
        </>
      )}

      {draft.kind === "ok" && (
        <InnerBox>
          <small style={{ display: "block", fontWeight: 700 }}>{draft.draft.subject}</small>
          <small
            style={{
              display: "-webkit-box",
              WebkitLineClamp: 3,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
              whiteSpace: "pre-line",
              color: color.muted,
            }}
          >
            {draft.draft.final_body ?? draft.draft.ai_body}
          </small>
          <small>
            <Link href="/drafts/">{TEXT.edit}</Link>
          </small>
        </InnerBox>
      )}
      {draft.kind === "error" && (
        <p role="alert" style={{ margin: 0, color: color.danger }}>
          <small>✖ {draft.message}</small>
        </p>
      )}

    </BoardCard>
  );
}
