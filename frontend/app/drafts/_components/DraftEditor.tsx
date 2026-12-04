"use client";
// B2-04 본문 수정·저장·복사 (KHW). AI 초안과 수정본 나란히 보기.
import { type ClipboardEvent, type CSSProperties, type UIEvent, useEffect, useMemo, useRef, useState } from "react";
import { color } from "../../../components/ui/tokens";
import { saveDraft } from "../../../lib/api/b2/drafts";
import type { MailDraft } from "../../../lib/types/core";
import { lineDiff } from "./lineDiff";
import { MailCopyBar } from "./MailCopyBar";
import { type Deco, HL_COLOR, toggleDeco } from "./highlight";
import { TableEditor } from "./TableEditor";
import { cleanCell, findTables, headerForPaste, insertTableAt, lineAt, looksLikeHeader, parseTsv, replaceTable } from "./tableText";

// 고친 곳 표시 색 (글자색만으로 구분하지 않게 배경색 + 안내 문구를 함께 쓴다)
// 노랑은 메일에 실제로 칠해지는 형광펜에만 쓴다. 화면에만 보이는 표시는 초록·분홍·파랑 (12/3 KHW)
const EDIT_MARK = "#dcf5e3"; // 담당자가 새로 쓰거나 고친 줄 (연한 초록)
const AI_MARK = "#fde1df"; // AI 초안에서 바뀌거나 지운 줄 (연한 빨강)
const TABLE_MARK = "#d6e6ff"; // [표 고치기]에서 고른 표가 본문 어디 있는지 (연한 파랑)

const TEXT = {
  saved: "저장했습니다.",
  savedRevoked: "저장했습니다. 본문이 바뀌어 승인이 풀렸습니다.",
  unchanged: "바뀐 내용이 없어 저장하지 않았습니다.",
  failed: "저장하지 못했습니다",
  loadedAi: "AI 초안을 본문에 불러왔습니다. [저장]을 눌러야 반영됩니다.",
  dirty: "● 저장 안 됨",
  aiLabel: "AI 초안 (원본 · 읽기만)",
  editLabel: "보낼 본문 (여기서 고침)",
  showMarks: "고친 곳 표시",
  noChange: "AI 초안과 같아요 (고친 곳 없음)",
  changed: (n: number) => `AI 초안에서 고친 곳 ${n}군데`,
  legendEdit: "고친 줄",
  legendAi: "AI 초안에서 바뀌거나 지운 줄 (나란히 보기)",
  pastedRows: (n: number) => `엑셀에서 ${n}행을 이 표 끝에 붙였어요. 열 수가 다르면 [표 고치기]에서 확인해 주세요. [저장]을 눌러야 반영돼요.`,
  pastedTable: "엑셀 내용을 새 표로 넣었어요. 복사한 첫 행을 열 이름으로 썼어요. [저장]을 눌러야 반영돼요.",
  highlight: "🖍 형광펜",
  highlightTitle: "본문에서 고른 글자에 노란 형광펜을 칠해요. 칠한 곳을 다시 고르고 누르면 지워요. 여러 줄이나 표 줄을 고르면 줄(행) 전체를 칠해요. 굵게는 Ctrl+B, 밑줄은 Ctrl+U.",
  highlightNone: "꾸밀 글자를 본문에서 먼저 골라 주세요.",
  decorated: {
    "**": "굵게 했어요(본문에는 **글자**로 보여요). 다시 Ctrl+B를 누르면 풀려요. [저장]을 눌러야 반영돼요.",
    "__": "밑줄을 그었어요(본문에는 __글자__로 보여요). 다시 Ctrl+U를 누르면 풀려요. [저장]을 눌러야 반영돼요.",
  } as Record<string, string>,
  highlighted: "형광펜을 칠했어요(본문에는 ==글자==로 보여요). 메일에서는 노란 바탕이에요. [저장]을 눌러야 반영돼요.",
  pastedGuess: (g: string) => `엑셀 내용을 새 표로 넣었어요. 복사한 칸에 열 이름이 없어 '${g}' 열 이름을 붙였어요. 다르면 [표 고치기]에서 고쳐 주세요. [저장]을 눌러야 반영돼요.`,
};

/** 엑셀에서 복사한 칸(탭으로 나뉜 글)을 붙여 넣으면 표 줄로 바꾼다. 결과: [새 본문, 안내] 또는 null(일반 붙여넣기). */
function pasteExcel(body: string, pos: number, text: string): [string, string] | null {
  const rows = parseTsv(text);
  if (!rows) return null;
  const line = lineAt(body, pos);
  const inside = findTables(body).find((t) => line >= t.start && line < t.end);
  if (inside) {
    // 커서가 표 안에 있으면 그 표 끝에 행으로 붙인다 (열 이름 행까지 복사했으면 그 행은 뺀다)
    const same = rows[0].map(cleanCell).join("|") === inside.header.map(cleanCell).join("|");
    const data = same || looksLikeHeader(rows[0], inside.header) ? rows.slice(1) : rows;
    return [replaceTable(body, inside, { header: inside.header, rows: [...inside.rows, ...data] }), TEXT.pastedRows(data.length)];
  }
  // 표 밖: 새 표. 첫 행이 열 이름이 아니면 알맞은 열 이름을 붙인다
  const { header, data, guess } = headerForPaste(rows);
  const [next] = insertTableAt(body, pos, header, data.length > 0 ? data : [header.map(() => "")]);
  return [next, guess ? TEXT.pastedGuess(guess) : TEXT.pastedTable];
}

// 메일에는 안 나가는 표시 기호: == ** __ (꾸밈), 표 칸 전체 ^ < (합친 칸), " // " (칸 안 줄바꿈).
// 글상자 글자색은 바꿀 수 없어서, 뒤 색 층에서 기호 뒤에 연한 회색을 깔아 "표시 기호"임을 보여 준다 (12/4 KHW).
const SIGN_MARK = "#e4e7ec";
const SIGNS = /(==|\*\*|__| \/\/ |(?<=\|\s*)[\^<](?=\s*\|))/g;
const HAS_SIGN = /==.+?==|\*\*.+?\*\*|__.+?__| \/\/ |\|\s*[\^<]\s*\|/;
const withSigns = (text: string) =>
  text.split(SIGNS).map((part, k) =>
    k % 2 === 1 ? <span key={k} style={{ background: SIGN_MARK, borderRadius: 2 }}>{part}</span> : part);

/** 글자는 안 보이게 하고 고친 줄에만 배경색을 칠한 같은 글. 본문 뒤에 깔거나 AI 칸에 쓴다. */
function Marked({ text, marks, bg, showText, focus }: {
  text: string;
  marks: Set<number>;
  bg: string;
  showText: boolean;
  focus?: [number, number] | null; // 이 줄들(시작~끝 앞)은 파랑으로 칠한다 (고른 표)
}) {
  const lines = text.split("\n");
  const inFocus = (i: number) => !!focus && i >= focus[0] && i < focus[1];
  // "==글자==" 형광펜 부분은 메일처럼 노랗게 (줄 색 위에 겹쳐 칠한다)
  const withHl = (line: string) =>
    line.split(/(==.+?==)/g).map((part, k) =>
      k % 2 === 1 ? <span key={k} style={{ background: HL_COLOR }}>{withSigns(part)}</span> : <span key={k}>{withSigns(part)}</span>);
  return (
    <>
      {lines.map((line, i) => (
        <span key={i}>
          {inFocus(i) || marks.has(i) ? (
            <mark style={{ background: inFocus(i) ? TABLE_MARK : bg, color: showText ? "inherit" : "transparent", borderRadius: 3 }}>{line ? withHl(line) : " "}</mark>
          ) : (
            <span style={{ color: showText ? "inherit" : "transparent" }}>{withHl(line)}</span>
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
  // [표 고치기]에서 고른 표의 본문 줄 범위. 본문을 그 위치로 스크롤하고 파랑으로 칠한다.
  const [tableLines, setTableLines] = useState<[number, number] | null>(null);
  const aiRef = useRef<HTMLPreElement>(null);
  const backRef = useRef<HTMLDivElement>(null);
  const editRef = useRef<HTMLTextAreaElement>(null);
  // 담당자가 본문을 눌러 커서를 둔 적이 있는지 (없으면 새 표는 커서 대신 맞는 섹션 끝에 넣는다)
  const cursorSet = useRef(false);
  const markCursor = () => { cursorSet.current = true; };

  const hasHl = HAS_SIGN.test(body); // 본문에 형광펜·표시 기호가 있으면 뒤 색 층을 깔아 노랑·회색으로 보인다

  /** 고른 글자 꾸미기: 형광펜 버튼, Ctrl+B 굵게, Ctrl+U 밑줄 (메일 모양은 서버 mail_html.py). */
  function decorate(m: Deco) {
    const el = editRef.current;
    const r = el ? toggleDeco(body, el.selectionStart, el.selectionEnd, m) : null;
    if (!el || !r) {
      setMsg(TEXT.highlightNone);
      return;
    }
    const [next, s, e] = r;
    setBody(next);
    setTableLines(null);
    setMsg(TEXT.decorated[m] ?? TEXT.highlighted);
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(s, e); });
  }
  // 어느 쪽을 스크롤해도 AI 초안·본문·뒤에 깐 색 표시가 같은 위치로 함께 움직인다.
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

  // 고른 표가 바뀌면 본문을 그 표 위치로 스크롤한다 (색 표시 층에서 그 줄 위치를 재서 맞춘다)
  useEffect(() => {
    if (!tableLines) return;
    const line = backRef.current?.children[tableLines[0]] as HTMLElement | undefined;
    const ta = editRef.current;
    if (!line || !ta) return;
    ta.scrollTop = Math.max(0, line.offsetTop - 40);
    if (backRef.current) backRef.current.scrollTop = ta.scrollTop; // 막 생긴 색 표시 층도 같은 위치로
  }, [tableLines]);
  useEffect(() => {
    setTableLines(null);
  }, [draft.id]);

  function onPaste(e: ClipboardEvent<HTMLTextAreaElement>) {
    const r = pasteExcel(body, e.currentTarget.selectionStart, e.clipboardData.getData("text/plain"));
    if (!r) return; // 탭이 없는 글은 보통 붙여넣기
    e.preventDefault();
    setBody(r[0]);
    setMsg(r[1]);
  }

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
      {/* [표 고치기]·[새 표 넣기]: 세로줄(|)을 직접 세지 않고 칸으로 고친다 */}
      <TableEditor key={draft.id} kind={draft.kind} body={body} disabled={draft.status === "sent"}
        getCursor={() => (cursorSet.current ? editRef.current?.selectionStart ?? null : null)}
        onChange={(next, m) => { setBody(next); setMsg(m); }}
        onReveal={setTableLines}
        tools={
          // 누르는 동안 본문 고르기가 풀리지 않게 mousedown을 막는다
          <button type="button" title={TEXT.highlightTitle} disabled={draft.status === "sent"}
            onMouseDown={(e) => e.preventDefault()} onClick={() => decorate("==")}
            style={{ background: "#fffbcc" }}>{TEXT.highlight}</button>
        } />
      <div style={{ display: "flex", gap: 8, marginTop: side ? 4 : 8 }}>
        {side && (
          <pre ref={aiRef} onScroll={syncScroll} style={{ ...BOX, background: color.frame }}>
            {marks ? <Marked text={draft.ai_body} marks={diff.aiChanged} bg={AI_MARK} showText /> : draft.ai_body}
          </pre>
        )}
        {/* 본문 안에는 색을 칠할 수 없어서, 같은 모양의 색 표시 층을 뒤에 깔고 본문 바탕을 투명하게 한다 */}
        <div style={{ position: "relative", flex: "1 1 0", minWidth: 0, height: BOX.height }}>
          {(marks || tableLines || hasHl) && (
            <div ref={backRef} aria-hidden style={{ ...BOX, position: "absolute", inset: 0, width: "100%", background: color.surface, pointerEvents: "none" }}>
              <Marked text={body} marks={marks ? diff.editChanged : new Set<number>()} bg={EDIT_MARK} showText={false} focus={tableLines} />
            </div>
          )}
          <textarea ref={editRef} value={body} onChange={(e) => { setBody(e.target.value); setTableLines(null); }}
            onMouseUp={markCursor} onKeyUp={markCursor}
            onKeyDown={(e) => {
              // 메일에 쓰는 꾸밈 단축키: Ctrl+B 굵게, Ctrl+U 밑줄
              if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return;
              const k = e.key.toLowerCase();
              if (k !== "b" && k !== "u") return;
              e.preventDefault();
              decorate(k === "b" ? "**" : "__");
            }} onPaste={onPaste} onScroll={syncScroll}
            style={{ ...BOX, position: "relative", width: "100%", background: marks || tableLines || hasHl ? "transparent" : color.surface }} />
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
      {/* [복사]·[메일 모양 보기]: 본문에 있는 글 그대로(저장 전이어도) 메일 모양으로 */}
      <MailCopyBar draftId={draft.id} body={body} />
    </div>
  );
}
