"use client";
// B2-07 'AI활용 주간 검역 정보 만들기' (KHW, SAMC 12/10 답 [4]-2).
// 글·PDF·캡처 사진·hwpx·텍스트를 올리고 [요약하기] → AI가 '주간 검역 정보 안내' 모양으로 요약 → [글상자에 넣기].
// 저장은 하지 않는다: 오늘의 팁 칸에서 담당자가 확인하고 [저장]을 눌러야 들어간다. 올린 파일도 서버에 남지 않는다.
// 고객사 이름: 글은 서버가 가리고, PDF는 서버가 검사해 막고, 사진·스캔 PDF는 아래 체크가 있어야 보낸다.
// 12/12 KHW: 맨 위 [이번 주 게시판 글에서 고르기] — 정책소식·뉴스레터는 그 주 소식이라 팁 재료로 고른다.
// 고르면 글 상자·출처 칸이 채워지고, 그다음은 올린 글과 똑같이 요약한다.
import { useEffect, useRef, useState, type ClipboardEvent } from "react";
import { AiBadge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import { getBoardPosts, summarizeUpload, type UploadFile } from "../../../lib/api/b2/tips";
import type { BoardPost, TipDraft } from "../../../lib/types/b2";

const MAX_FILES = 5;
const MAX_MB = 10;
const ACCEPT = ".pdf,.png,.jpg,.jpeg,.webp,.gif,.hwpx,.txt,.md,.csv";

const TEXT = {
  title: "AI활용 주간 검역 정보 만들기",
  lead: "안내할 자료를 올리고 [요약하기]를 누르면 AI가 '주간 검역 정보 안내' 모양으로 요약해요. 올린 자료에 있는 내용만 써요.",
  textLabel: "글 붙여넣기 (선택)",
  textHint: "자료 글을 붙여넣거나, 캡처 사진을 여기에 붙여넣으세요(Ctrl+V). 글 속 고객사 이름은 자동으로 가려요.",
  files: "파일 올리기 (선택)",
  filesHint: `PDF · 사진(PNG·JPG·WEBP) · 한글(hwpx) · 텍스트(txt) · ${MAX_FILES}개까지 · 하나에 ${MAX_MB}MB까지. hwp는 hwpx나 PDF로 저장해 올려 주세요.`,
  remove: "빼기",
  sourceName: "출처 이름",
  sourceNamePh: "예: 식약처 보도자료 '…'",
  sourceUrl: "출처 링크",
  sourceUrlPh: "https://…  (없으면 메일에서 빠져요)",
  ack: "고객사 이름이 없는 자료예요 (사진·스캔 PDF는 글자를 검사할 수 없어 직접 확인해 주세요)",
  summarize: "요약하기",
  again: "다시 요약하기",
  working: "요약하는 중이에요… (파일이 크면 1~2분 걸려요)",
  put: "글상자에 넣기",
  close: "닫기",
  tooMany: `파일은 ${MAX_FILES}개까지 올릴 수 있어요.`,
  tooBig: (name: string) => `'${name}' 파일이 ${MAX_MB}MB를 넘어요. 필요한 쪽만 잘라 올려 주세요.`,
  pasted: (n: number) => `붙여넣은 사진 ${n}.png`,
  resultNote: "아래 글은 저장 전이에요. [글상자에 넣기] 뒤 오늘의 팁 칸에서 확인하고 [저장]을 눌러 주세요.",
  board: "이번 주 게시판 글에서 고르기",
  boardHint: "자료 선별에서 관련으로 정한 정책소식·뉴스레터 글이에요. 고르면 아래 글 상자와 출처가 채워져요.",
  boardLoading: "불러오는 중…",
  boardNone: "이번 주 게시판 글 없음",
  boardSource: (p: BoardPost) => `${p.source_name} '${p.title}'`,
  boardReplace: "글 상자에 쓴 글이 있어요. 고른 게시판 글로 바꿀까요? (지금 글은 사라져요)",
};

/** 게시판 글을 글 상자에 넣을 때의 글 */
function postText(p: BoardPost): string {
  return `${p.title}\n\n${p.body}`.trim();
}

/** "2026-12-10" → "12/10" */
function md(iso: string | null): string {
  return iso ? `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}` : "";
}

function readBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).replace(/^data:[^,]*,/, ""));
    r.onerror = () => reject(new Error(`'${file.name}' 파일을 읽지 못했어요`));
    r.readAsDataURL(file);
  });
}

// 사진은 늘 체크가 필요하다. PDF는 글자가 있으면 서버가 검사하므로 필요 없고,
// 스캔 PDF(글자 없음)일 때만 서버가 "검사할 수 없어요"라고 알려 주면 그때 체크 칸을 보인다.
const SERVER_ASKS_ACK = "검사할 수 없어요"; // config/b2/tips.json upload.texts.need_ack 문구의 일부

function isImage(f: UploadFile): boolean {
  return f.mime.startsWith("image/");
}

export function TipUploadDialog({ runId, onPut, onClose }: {
  runId: number;
  onPut: (d: TipDraft) => void; // [글상자에 넣기]
  onClose: () => void;
}) {
  const [text, setText] = useState("");
  const [files, setFiles] = useState<UploadFile[]>([]);
  const [sourceName, setSourceName] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<TipDraft | null>(null);
  const [pastedCount, setPastedCount] = useState(0);
  const [scanAsked, setScanAsked] = useState(false); // 서버가 스캔 PDF라 체크가 필요하다고 함
  const [board, setBoard] = useState<BoardPost[] | null>(null); // null = 불러오는 중
  const [boardError, setBoardError] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const resultBox = useRef<HTMLDivElement>(null);

  // 요약이 나오면 결과·[글상자에 넣기]가 보이게 창 안에서 내려 준다 (12/12: 창 아래에 있어 안 보였다)
  useEffect(() => {
    if (result) resultBox.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [result]);

  useEffect(() => {
    let alive = true;
    getBoardPosts(runId)
      .then((r) => alive && setBoard(r.items))
      .catch((e: unknown) => {
        if (!alive) return;
        setBoard([]);
        setBoardError(e instanceof Error ? e.message : "실패");
      });
    return () => {
      alive = false;
    };
  }, [runId]);

  function pickPost(p: BoardPost) {
    // 직접 쓴 글이 있으면 바꾸기 전에 묻는다. 게시판 글끼리 바꿀 때는 묻지 않는다 (#181 리뷰)
    const fromBoard = (board ?? []).some((q) => postText(q) === text);
    if (text.trim() && !fromBoard && !window.confirm(TEXT.boardReplace)) return;
    setPicked(p.item_id);
    setText(postText(p));
    setSourceName(TEXT.boardSource(p));
    setSourceUrl(p.url ?? "");
    setResult(null);
    setError(null);
  }

  async function add(list: File[], pastedName = false) {
    setError(null);
    if (files.length + list.length > MAX_FILES) return setError(TEXT.tooMany);
    const big = list.find((f) => f.size > MAX_MB * 1024 * 1024);
    if (big) return setError(TEXT.tooBig(big.name));
    try {
      let n = pastedCount;
      const read = await Promise.all(list.map(async (f) => {
        const name = pastedName ? TEXT.pasted(++n) : f.name;
        return { name, mime: f.type, data: await readBase64(f) };
      }));
      setPastedCount(n);
      setFiles((prev) => [...prev, ...read]);
      setScanAsked(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "실패");
    }
  }

  // 캡처 사진은 Ctrl+V로 바로 붙여넣는다 (글은 평소처럼 글상자에 들어감)
  function onPaste(e: ClipboardEvent<HTMLTextAreaElement>) {
    const images = Array.from(e.clipboardData.files).filter((f) => f.type.startsWith("image/"));
    if (images.length === 0) return;
    e.preventDefault();
    void add(images, true);
  }

  const showAck = files.some(isImage) || scanAsked;
  const empty = !text.trim() && files.length === 0;

  async function summarize() {
    setBusy(true);
    setError(null);
    try {
      setResult(await summarizeUpload(runId, {
        text, files, source_name: sourceName, source_url: sourceUrl, no_customer_ack: ack,
      }));
    } catch (e) {
      const message = e instanceof Error ? e.message : "실패";
      if (message.includes(SERVER_ASKS_ACK)) setScanAsked(true);
      setError(message);
    } finally {
      setBusy(false);
    }
  }

  const field = { display: "block", width: "100%", boxSizing: "border-box", marginTop: 4 } as const;
  return (
    <div role="dialog" aria-modal="true" aria-label={TEXT.title}
      style={{ position: "fixed", inset: 0, background: "rgba(20,30,50,0.35)", zIndex: 50, display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div style={{ background: color.card, borderRadius: 10, boxShadow: color.shadow, width: "min(760px, 94vw)", maxHeight: "90vh", overflow: "auto", padding: 20, color: color.text }}>
        <h3 style={{ margin: "0 0 6px" }}>{TEXT.title}</h3>
        <p style={{ margin: "0 0 14px", color: color.muted, fontSize: 13 }}>{TEXT.lead}</p>

        <div style={{ fontWeight: 600 }}>{TEXT.board}</div>
        <div style={{ color: color.muted, fontSize: 12, margin: "2px 0 6px" }}>{TEXT.boardHint}</div>
        {board === null ? (
          <div style={{ color: color.muted, fontSize: 13, marginBottom: 12 }}>{TEXT.boardLoading}</div>
        ) : boardError ? (
          <div role="alert" style={{ color: color.warning, fontSize: 13, marginBottom: 12 }}>⚠ {boardError}</div>
        ) : board.length === 0 ? (
          <div style={{ color: color.muted, fontSize: 13, marginBottom: 12 }}>{TEXT.boardNone}</div>
        ) : (
          <ul role="listbox" aria-label={TEXT.board}
            style={{ listStyle: "none", margin: "0 0 12px", padding: 6, maxHeight: 190, overflow: "auto", border: `1px solid ${color.border}`, borderRadius: 12 }}>
            {board.map((p) => {
              const on = p.item_id === picked;
              return (
                <li key={p.item_id} role="option" aria-selected={on}>
                  <button type="button" disabled={busy} onClick={() => pickPost(p)}
                    style={{ all: "unset", boxSizing: "border-box", width: "100%", cursor: "pointer", display: "flex", alignItems: "center", gap: 10, padding: "8px 10px", borderRadius: 10, background: on ? color.primarySoft : "transparent" }}
                    onMouseEnter={(e) => { if (!on) e.currentTarget.style.background = color.frame; }}
                    onMouseLeave={(e) => { if (!on) e.currentTarget.style.background = "transparent"; }}>
                    <span style={{ width: 14, color: color.primary, fontWeight: 800 }}>{on ? "✓" : ""}</span>
                    <span style={{ display: "grid", gap: 2, flex: 1, minWidth: 0 }}>
                      <span style={{ fontWeight: 700, color: on ? color.primary : color.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.title}</span>
                      <span style={{ fontSize: 12, color: color.muted }}>{[md(p.posted_at), p.source_name].filter(Boolean).join(" · ")}</span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}

        <label style={{ fontWeight: 600 }}>{TEXT.textLabel}
          <textarea value={text} onChange={(e) => setText(e.target.value)} onPaste={onPaste} rows={6}
            placeholder={TEXT.textHint} style={field} />
        </label>

        <div style={{ marginTop: 12, fontWeight: 600 }}>{TEXT.files}</div>
        <input type="file" multiple accept={ACCEPT} disabled={busy} style={{ marginTop: 4 }}
          onChange={(e) => { void add(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
        <div style={{ color: color.muted, fontSize: 12, marginTop: 2 }}>{TEXT.filesHint}</div>
        {files.length > 0 && (
          <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
            {files.map((f, i) => (
              <li key={`${f.name}-${i}`}>
                {f.name}{" "}
                <button type="button" disabled={busy} onClick={() => { setFiles((p) => p.filter((_, j) => j !== i)); setScanAsked(false); }}>{TEXT.remove}</button>
              </li>
            ))}
          </ul>
        )}

        <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
          <label style={{ flex: 1, fontWeight: 600 }}>{TEXT.sourceName}
            <input value={sourceName} onChange={(e) => setSourceName(e.target.value)} placeholder={TEXT.sourceNamePh} style={field} />
          </label>
          <label style={{ flex: 1, fontWeight: 600 }}>{TEXT.sourceUrl}
            <input value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} placeholder={TEXT.sourceUrlPh} style={field} />
          </label>
        </div>

        {showAck && (
          <label style={{ display: "block", marginTop: 12, color: color.warning }}>
            <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> {TEXT.ack}
          </label>
        )}

        <div style={{ marginTop: 14 }}>
          <button type="button" className="primary" disabled={busy || empty} onClick={() => void summarize()}>
            {result ? TEXT.again : TEXT.summarize}
          </button>{" "}
          <button type="button" disabled={busy} onClick={onClose}>{TEXT.close}</button>
          {busy && <span style={{ marginLeft: 8, color: color.muted }}>{TEXT.working}</span>}
        </div>
        {error && <p style={{ color: color.danger, margin: "10px 0 0" }}>{error}</p>}

        {result && (
          <div ref={resultBox} style={{ marginTop: 14, borderTop: `1px solid ${color.border}`, paddingTop: 12 }}>
            <AiBadge />
            {result.warnings.length > 0 && (
              <ul style={{ color: color.warning, margin: "6px 0" }}>
                {result.warnings.map((w, i) => <li key={`${i}-${w}`}>{w}</li>)}
              </ul>
            )}
            <textarea readOnly value={result.text} rows={10} style={field} aria-label={TEXT.title} />
            <p style={{ color: color.muted, fontSize: 13, margin: "6px 0" }}>{TEXT.resultNote}</p>
            <button type="button" className="primary" disabled={busy} onClick={() => onPut(result)}>{TEXT.put}</button>
          </div>
        )}
      </div>
    </div>
  );
}
