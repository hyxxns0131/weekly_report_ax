"use client";
// B2-04 본문 수정·저장·복사 (KHW). AI 초안과 수정본 나란히 보기.
import { type CSSProperties, type UIEvent, useEffect, useMemo, useRef, useState } from "react";
import { color } from "../../../components/ui/tokens";
import { saveDraft } from "../../../lib/api/b2/drafts";
import type { MailDraft } from "../../../lib/types/core";
import { lineDiff } from "./lineDiff";
import { MailCopyBar } from "./MailCopyBar";

// 고친 곳 표시 색 (글자색만으로 구분하지 않게 배경색 + 안내 문구를 함께 쓴다)
const EDIT_MARK = "#fff1a8"; // 담당자가 새로 쓰거나 고친 줄 (노랑)
const AI_MARK = "#fde1df"; // AI 초안에서 바뀌거나 지운 줄 (연한 빨강)

const TEXT = {
  saved: "저장했습니다.",
  savedRevoked: "저장했습니다. 본문이 바뀌어 승인이 풀렸습니다.",
  unchanged: "바뀐 내용이 없어 저장하지 않았습니다.",
  failed: "저장하지 못했습니다",
  loadedAi: "AI 초안을 글상자에 불러왔습니다. [저장]을 눌러야 반영됩니다.",
  dirty: "● 저장 안 됨",
  aiLabel: "AI 초안 (원본 · 읽기만)",
  editLabel: "보낼 본문 (여기서 고침)",
  showMarks: "고친 곳 표시",
  noChange: "AI 초안과 같아요 (고친 곳 없음)",
  changed: (n: number) => `AI 초안에서 고친 곳 ${n}군데`,
  legendEdit: "고친 줄",
  legendAi: "AI 초안에서 바뀌거나 지운 줄 (나란히 보기)",
};

/** 글자는 안 보이게 하고 고친 줄에만 배경색을 칠한 같은 글. 글상자 뒤에 깔거나 AI 칸에 쓴다. */
function Marked({ text, marks, bg, showText }: { text: string; marks: Set<number>; bg: string; showText: boolean }) {
  const lines = text.split("\n");
  return (
    <>
      {lines.map((line, i) => (
        <span key={i}>
          {marks.has(i) ? (
            <mark style={{ background: bg, color: showText ? "inherit" : "transparent", borderRadius: 3 }}>{line || " "}</mark>
          ) : (
            <span style={{ color: showText ? "inherit" : "transparent" }}>{line}</span>
          )}
          {i < lines.length - 1 ? "\n" : " "}
        </span>
      ))}
    </>
  );
}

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
  const [marks, setMarks] = useState(true);
  const aiRef = useRef<HTMLPreElement>(null);
  const backRef = useRef<HTMLDivElement>(null);
  const editRef = useRef<HTMLTextAreaElement>(null);
  // 어느 쪽을 스크롤해도 AI 초안·글상자·뒤에 깐 색 표시가 같은 위치로 함께 움직인다.
  // (같은 값을 넣으면 스크롤 이벤트가 다시 생기지 않아 서로 부르며 멈추지 않는 일은 없다)
  function syncScroll(e: UIEvent<HTMLElement>) {
    const top = e.currentTarget.scrollTop;
    for (const el of [aiRef.current, editRef.current, backRef.current]) {
      if (el && el !== e.currentTarget && el.scrollTop !== top) el.scrollTop = top;
    }
  }
  const diff = useMemo(() => lineDiff(draft.ai_body, body), [draft.ai_body, body]);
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
      <label style={{ marginLeft: 16 }}><input type="checkbox" checked={marks} onChange={(e) => setMarks(e.target.checked)} /> {TEXT.showMarks}</label>
      <span style={{ marginLeft: 12, fontSize: 13, color: color.muted }}>
        {diff.blocks === 0 ? TEXT.noChange : TEXT.changed(diff.blocks)}
        {marks && diff.blocks > 0 && (
          <>
            {" · "}<mark style={{ background: EDIT_MARK, padding: "0 4px", borderRadius: 3 }}>{TEXT.legendEdit}</mark>
            {side && <>{" "}<mark style={{ background: AI_MARK, padding: "0 4px", borderRadius: 3 }}>{TEXT.legendAi}</mark></>}
          </>
        )}
      </span>
      {side && (
        <div style={{ display: "flex", gap: 8, marginTop: 8, fontSize: 13, fontWeight: 600, color: color.muted }}>
          <span style={{ flex: "1 1 0" }}>{TEXT.aiLabel}</span>
          <span style={{ flex: "1 1 0" }}>{TEXT.editLabel}</span>
        </div>
      )}
      <div style={{ display: "flex", gap: 8, marginTop: side ? 4 : 8 }}>
        {side && (
          <pre ref={aiRef} onScroll={syncScroll} style={{ ...BOX, background: color.frame }}>
            {marks ? <Marked text={draft.ai_body} marks={diff.aiChanged} bg={AI_MARK} showText /> : draft.ai_body}
          </pre>
        )}
        {/* 글상자 안에는 색을 칠할 수 없어서, 같은 모양의 색 표시 층을 뒤에 깔고 글상자 바탕을 투명하게 한다 */}
        <div style={{ position: "relative", flex: "1 1 0", minWidth: 0, height: BOX.height }}>
          {marks && (
            <div ref={backRef} aria-hidden style={{ ...BOX, position: "absolute", inset: 0, width: "100%", background: color.surface, pointerEvents: "none" }}>
              <Marked text={body} marks={diff.editChanged} bg={EDIT_MARK} showText={false} />
            </div>
          )}
          <textarea ref={editRef} value={body} onChange={(e) => setBody(e.target.value)} onScroll={syncScroll}
            style={{ ...BOX, position: "relative", width: "100%", background: marks ? "transparent" : color.surface }} />
        </div>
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
      {dirty && <span style={{ color: color.warning, marginLeft: 8 }}>{TEXT.dirty}</span>}
      {msg && <span style={{ color: color.muted, marginLeft: 8 }}>{msg}</span>}
      {/* [복사]·[메일 모양 보기]: 글상자에 있는 글 그대로(저장 전이어도) 메일 모양으로 */}
      <MailCopyBar draftId={draft.id} body={body} />
    </div>
  );
}
