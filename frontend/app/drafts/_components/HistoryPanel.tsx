"use client";
// B2-04 수정 이력 (KHW). 그때 본문 펼쳐 보기 + [이 글로 되돌리기] (되돌려도 이력이 하나 더 쌓인다).
// 12/8 KHW: 이력이 '지금 본문' 1건뿐이면 되돌릴 곳이 없어 버튼이 안 보였다. 맨 아래에 'AI 초안 (처음 만든 글)'을
//   늘 두어, 고친 적이 있으면 언제든 처음 글로 되돌릴 수 있게 한다 (위쪽 [⋯] → [AI 초안 불러오기]와 같은 글).
import { useEffect, useState } from "react";
import { color } from "../../../components/ui/tokens";
import { getHistory, saveDraft } from "../../../lib/api/b2/drafts";
import type { DraftHistoryRow } from "../../../lib/types/b2";
import type { MailDraft } from "../../../lib/types/core";

const TEXT = {
  title: "수정 이력",
  restore: "이 글로 되돌리기",
  current: "지금 본문",
  aiFirst: "AI 초안 (처음 만든 글)",
  confirm: "이 본문으로 되돌릴까요? 승인된 초안이면 승인이 풀립니다.",
  confirmDirty: "본문에 저장하지 않은 수정이 있습니다. 되돌리면 그 수정은 사라집니다. 이 본문으로 되돌릴까요?",
  restored: "되돌렸습니다.",
  failed: "되돌리지 못했습니다",
  loadFailed: "수정 이력을 불러오지 못했습니다",
};

export function HistoryPanel({ draft, dirty, onRestored }: {
  draft: MailDraft;
  dirty: boolean;
  onRestored: () => void;
}) {
  const [rows, setRows] = useState<DraftHistoryRow[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const version = draft.final_body ?? "";
  useEffect(() => {
    getHistory(draft.id)
      .then(setRows)
      .catch(() => { setRows([]); setMsg(TEXT.loadFailed); });
  }, [draft.id, version]);
  // 되돌린 뒤 다시 불러와도 "되돌렸습니다" 안내는 남기고, 다른 초안으로 바꿀 때만 지운다.
  useEffect(() => {
    setMsg(null);
  }, [draft.id]);

  // 고친 적이 있으면(지금 본문이 AI 초안과 다르면) 맨 아래에 AI 초안을 둔다
  const edited = draft.final_body !== null && draft.final_body !== draft.ai_body;
  if (rows.length === 0 && !edited) return msg ? <p style={{ color: color.muted }}>{msg}</p> : null;
  const locked = draft.status === "sent";

  async function restore(body: string) {
    if (!window.confirm(dirty ? TEXT.confirmDirty : TEXT.confirm)) return;
    try {
      await saveDraft(draft.id, body);
      setMsg(TEXT.restored);
      onRestored();
    } catch (e) {
      setMsg(`${TEXT.failed}: ${e instanceof Error ? e.message : ""}`);
    }
  }

  return (
    <details style={{ marginTop: 8 }}>
      <summary>{TEXT.title} {rows.length}건</summary>
      {msg && <p style={{ color: color.muted }}>{msg}</p>}
      <ul style={{ fontSize: 13, paddingLeft: 16 }}>
        {rows.map((r, i) => {
          const isCurrent = i === 0 && r.body === draft.final_body;
          return (
            <li key={`${r.edited_at}-${i}`} style={{ marginBottom: 6 }}>
              <details>
                <summary style={{ color: color.muted }}>
                  {r.edited_at} · {r.edited_by}{isCurrent ? ` (${TEXT.current})` : ""}
                </summary>
                <pre style={{ whiteSpace: "pre-wrap", background: color.background, padding: 8, margin: "4px 0" }}>{r.body}</pre>
                {!isCurrent && (
                  <button type="button" disabled={locked} onClick={() => void restore(r.body)}>{TEXT.restore}</button>
                )}
              </details>
            </li>
          );
        })}
        {edited && (
          <li style={{ marginBottom: 6 }}>
            <details>
              <summary style={{ color: color.muted }}>{TEXT.aiFirst}</summary>
              <pre style={{ whiteSpace: "pre-wrap", background: color.background, padding: 8, margin: "4px 0" }}>{draft.ai_body}</pre>
              <button type="button" disabled={locked} onClick={() => void restore(draft.ai_body)}>{TEXT.restore}</button>
            </details>
          </li>
        )}
      </ul>
    </details>
  );
}
