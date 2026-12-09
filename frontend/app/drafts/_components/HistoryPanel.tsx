"use client";
// B2-04 수정 이력 (KHW). 그때 본문 펼쳐 보기 + [이 글로 되돌리기] (되돌려도 이력이 하나 더 쌓인다).
// 12/8 KHW: 이력이 '지금 본문' 1건뿐이면 되돌릴 곳이 없어 버튼이 안 보였다. 맨 아래에 'AI 초안 (처음 만든 글)'을
//   늘 두어, 고친 적이 있으면 언제든 처음 글로 되돌릴 수 있게 한다 (위쪽 [⋯] → [AI 초안 불러오기]와 같은 글).
// 12/9 KHW: 시각은 "12/09 15:43"처럼 보인다(저장할 때의 한국 시각). 이력은 [저장]할 때만 쌓인다.
//   - 지금 본문과 같은 가장 최근 이력에 '지금 본문 · 언제 저장한 글'을 단다 (AI 초안과 같으면 그렇다고도 적는다).
//   - 지금 본문이 이력에 없으면(다시 만들기로 새 AI 초안이 됨) 'AI 초안 (지금 본문)'을 맨 위에 둔다.
//   - 지금 본문이 AI 초안과 다르면 맨 아래에 'AI 초안 (가장 최근에 만든 초안)'을 두어 되돌릴 수 있게 한다.
import { useEffect, useState } from "react";
import { color } from "../../../components/ui/tokens";
import { getHistory, saveDraft } from "../../../lib/api/b2/drafts";
import type { DraftHistoryRow } from "../../../lib/types/b2";
import type { MailDraft } from "../../../lib/types/core";

const TEXT = {
  title: "수정 이력",
  restore: "이 글로 되돌리기",
  current: "지금 본문",
  savedAt: (t: string) => `${t}에 저장한 글`,
  aiLatest: "AI 초안 (가장 최근에 만든 초안)",
  aiCurrent: "AI 초안 (지금 본문 · 가장 최근에 만든 초안)",
  sameAsAi: "가장 최근 AI 초안과 같음",
  confirm: "이 본문으로 되돌릴까요? 승인된 초안이면 승인이 풀립니다.",
  confirmDirty: "본문에 저장하지 않은 수정이 있습니다. 되돌리면 그 수정은 사라집니다. 이 본문으로 되돌릴까요?",
  restored: "되돌렸습니다.",
  failed: "되돌리지 못했습니다",
  loadFailed: "수정 이력을 불러오지 못했습니다",
};

/** "2026-12-09T15:43:45+09:00" → "12/09 15:43" (서버가 한국 시각으로 저장한다). */
function when(iso: string): string {
  const m = /^\d{4}-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso);
  return m ? `${m[1]}/${m[2]} ${m[3]}:${m[4]}` : iso;
}

export function HistoryPanel({ draft, dirty, onRestored }: {
  draft: MailDraft;
  dirty: boolean;
  onRestored: () => void;
}) {
  const [rows, setRows] = useState<DraftHistoryRow[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const version = `${draft.final_body ?? ""}|${draft.ai_body}`; // 본문이 바뀌면(다시 만들기 포함) 이력을 다시 읽는다
  useEffect(() => {
    getHistory(draft.id)
      .then(setRows)
      .catch(() => { setRows([]); setMsg(TEXT.loadFailed); });
  }, [draft.id, version]);
  // 되돌린 뒤 다시 불러와도 "되돌렸습니다" 안내는 남기고, 다른 초안으로 바꿀 때만 지운다.
  useEffect(() => {
    setMsg(null);
  }, [draft.id]);

  // 지금 본문 = 고친 본문, 없으면 AI 초안. 이력 중 지금 본문과 같은 가장 최근 글에 '지금 본문'을 단다.
  const current = draft.final_body ?? draft.ai_body;
  const currentAt = rows.findIndex((r) => r.body === current);
  // 지금 본문이 AI 초안과 다르면 맨 아래에 AI 초안을 둔다 (되돌리기용)
  const edited = current !== draft.ai_body;
  // 지금 본문이 이력에 없으면(다시 만들기로 새 AI 초안이 됨) 맨 위에 'AI 초안 (지금 본문)'을 둔다
  const aiIsCurrent = !edited && currentAt < 0 && rows.length > 0;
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
        {aiIsCurrent && (
          <li style={{ marginBottom: 6 }}>
            <details>
              <summary style={{ color: color.muted }}>{TEXT.aiCurrent}</summary>
              <pre style={{ whiteSpace: "pre-wrap", background: color.background, padding: 8, margin: "4px 0" }}>{draft.ai_body}</pre>
            </details>
          </li>
        )}
        {rows.map((r, i) => {
          const isCurrent = i === currentAt;
          const tag = isCurrent
            ? ` (${TEXT.current} · ${TEXT.savedAt(when(r.edited_at))}${edited ? "" : ` · ${TEXT.sameAsAi}`})`
            : "";
          return (
            <li key={`${r.edited_at}-${i}`} style={{ marginBottom: 6 }}>
              <details>
                <summary style={{ color: color.muted }}>
                  {when(r.edited_at)} · {r.edited_by}{tag}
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
              <summary style={{ color: color.muted }}>{TEXT.aiLatest}</summary>
              <pre style={{ whiteSpace: "pre-wrap", background: color.background, padding: 8, margin: "4px 0" }}>{draft.ai_body}</pre>
              <button type="button" disabled={locked} onClick={() => void restore(draft.ai_body)}>{TEXT.restore}</button>
            </details>
          </li>
        )}
      </ul>
    </details>
  );
}
