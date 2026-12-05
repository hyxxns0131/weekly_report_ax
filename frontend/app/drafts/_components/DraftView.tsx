// ③ 승인·복사 단계에서 보는 초안 본문 (읽기만). 고치려면 ② 메일 초안 단계로 돌아간다. (KHW)
import { color } from "../../../components/ui/tokens";
import type { MailDraft } from "../../../lib/types/core";
import { MailCopyBar } from "./MailCopyBar";

const TEXT = {
  subject: "제목:",
  readOnly: "읽기 전용 · 고치려면 ② 메일 초안에서 고친 뒤 [저장]해 주세요.",
};

export function DraftView({ draft }: { draft: MailDraft }) {
  const body = draft.final_body ?? draft.ai_body;
  return (
    <div style={{ marginBottom: 12 }}>
      <p style={{ margin: "0 0 6px" }}>
        <strong>{TEXT.subject}</strong> {draft.subject}
      </p>
      <p style={{ margin: "0 0 6px", color: color.muted, fontSize: 13 }}>{TEXT.readOnly}</p>
      <pre
        style={{
          whiteSpace: "pre-wrap",
          margin: 0,
          padding: 12,
          maxHeight: 420,
          overflow: "auto",
          fontFamily: "inherit",
          fontSize: 14,
          background: color.surface,
          border: `1px solid ${color.border}`,
          borderRadius: 8,
        }}
      >
        {body}
      </pre>
      <MailCopyBar draftId={draft.id} body={body} />
    </div>
  );
}
