"use client";
// B2-04 본문 수정·저장·복사 (KHW). AI 초안과 수정본 나란히 보기.
import { type CSSProperties, type UIEvent, useEffect, useRef, useState } from "react";
import { color } from "../../../components/ui/tokens";
import { saveDraft } from "../../../lib/api/b2/drafts";
import type { MailDraft } from "../../../lib/types/core";

const TEXT = {
  saved: "저장했습니다.",
  savedRevoked: "저장했습니다. 본문이 바뀌어 승인이 풀렸습니다.",
  unchanged: "바뀐 내용이 없어 저장하지 않았습니다.",
  failed: "저장하지 못했습니다",
  loadedAi: "AI 초안을 글상자에 불러왔습니다. [저장]을 눌러야 반영됩니다.",
  dirty: "● 저장 안 됨",
  aiLabel: "AI 초안 (원본 · 읽기만)",
  editLabel: "보낼 본문 (여기서 고침)",
};

// 나란히 볼 때 두 칸의 글자·줄 간격·여백·폭을 똑같이 맞춘다. 그래야 같은 글이 같은 줄에서 끊겨 비교하기 쉽다.
const BOX: CSSProperties = {
  flex: "1 1 0",
  minWidth: 0,
  boxSizing: "border-box",
  height: 560,
  margin: 0,
  padding: 10,
  overflow: "auto",
  fontFamily: "inherit",
  fontSize: 13,
  lineHeight: 1.6,
  letterSpacing: "normal",
  whiteSpace: "pre-wrap",
  overflowWrap: "break-word",
  border: `1px solid ${color.border}`,
  borderRadius: 10,
  resize: "none",
};

export function DraftEditor({ draft, onSaved, onDirtyChange }: {
  draft: MailDraft;
  onSaved: () => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [body, setBody] = useState("");
  const [side, setSide] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const aiRef = useRef<HTMLPreElement>(null);
  // 글상자를 스크롤하면 AI 초안도 같은 위치로 따라 움직인다.
  function syncScroll(e: UIEvent<HTMLTextAreaElement>) {
    if (aiRef.current) aiRef.current.scrollTop = e.currentTarget.scrollTop;
  }
  useEffect(() => {
    setBody(draft.final_body ?? draft.ai_body);
  }, [draft]);
  // 저장 뒤 다시 불러와도 "저장했습니다" 안내는 남기고, 다른 초안으로 바꿀 때만 지운다.
  useEffect(() => {
    setMsg(null);
  }, [draft.id]);
  // 저장 안 한 수정이 있는지 화면(page.tsx)에 알린다. 다른 초안으로 넘어가기 전에 물어보는 데 쓴다.
  const dirty = body !== (draft.final_body ?? draft.ai_body);
  useEffect(() => {
    onDirtyChange(dirty);
  }, [dirty, onDirtyChange]);

  return (
    <div>
      <p><strong>제목:</strong> {draft.subject}</p>
      <label><input type="checkbox" checked={side} onChange={(e) => setSide(e.target.checked)} /> AI 초안 나란히 보기</label>
      {side && (
        <div style={{ display: "flex", gap: 8, marginTop: 8, fontSize: 13, fontWeight: 600, color: color.muted }}>
          <span style={{ flex: "1 1 0" }}>{TEXT.aiLabel}</span>
          <span style={{ flex: "1 1 0" }}>{TEXT.editLabel}</span>
        </div>
      )}
      <div style={{ display: "flex", gap: 8, marginTop: side ? 4 : 8 }}>
        {side && <pre ref={aiRef} style={{ ...BOX, background: color.frame }}>{draft.ai_body}</pre>}
        <textarea value={body} onChange={(e) => setBody(e.target.value)} onScroll={syncScroll} style={{ ...BOX, background: color.surface }} />
      </div>
      <button type="button" disabled={draft.status === "sent"} onClick={async () => {
        if (body === (draft.final_body ?? draft.ai_body)) {
          setMsg(TEXT.unchanged);
          return;
        }
        try {
          await saveDraft(draft.id, body);
          setMsg(draft.status === "approved" ? TEXT.savedRevoked : TEXT.saved);
          onSaved();
        } catch (e) {
          setMsg(`${TEXT.failed}: ${e instanceof Error ? e.message : ""}`);
        }
      }}>저장</button>{" "}
      <button type="button" disabled={draft.status === "sent" || body === draft.ai_body} onClick={() => {
        setBody(draft.ai_body);
        setMsg(TEXT.loadedAi);
      }}>AI 초안 불러오기</button>{" "}
      <button type="button" onClick={async () => { await navigator.clipboard.writeText(body); setMsg("본문을 복사했습니다."); }}>복사</button>
      {dirty && <span style={{ color: color.warning, marginLeft: 8 }}>{TEXT.dirty}</span>}
      {msg && <span style={{ color: color.muted, marginLeft: 8 }}>{msg}</span>}
    </div>
  );
}
