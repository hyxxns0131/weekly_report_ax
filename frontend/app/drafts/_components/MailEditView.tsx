"use client";
// 메일 모양에서 바로 고치기 (3단계, 12/8 미팅 D-16, KHW).
// 담당자 요청: 고치기·메일 모양 화면을 오가지 않고, 보낼 모습 그대로 보면서 글·표 칸을 눌러 바로 고친다.
// - 메일 모양은 서버(send/mail_html.py)가 그린다. marks=true로 받으면 글 줄에 data-line, 표 칸에 data-r·data-c가 붙는다
// - 줄이나 칸을 누르면 그 자리에 같은 크기·글꼴·바탕의 입력 칸이 뜬다. 여러 줄은 끌어서 골라 한 번에 고친다
// - 고친 글은 본문 글(| 칸 | 줄, ^ <, //, == ** __, [글자](주소))로 돌려 넣는다
// - 링크는 주소를 숨기고 글자만 고친다 (linkEdit.ts). 링크가 빠지게 고치면 먼저 묻는다. 표 동작은 gridOps.ts (12/10: 옛 [표 고치기] 창은 지우고 여기로 모음)
// - 저장은 지금처럼 [저장] 버튼. 여기서 고친 것은 본문(body)만 바꾼다
// 12/9 KHW 의견: 머리줄 색이 메일과 같게, 도구 줄 3줄, 설명글 줄이기, 여러 줄 고르기,
//   고치는 동안 글자가 움직이지 않게 → 한 줄·한 칸은 그 자리에서 바로 고친다(contentEditable, domText.ts로 본문 글로 되돌림).
//   여러 줄을 끌어 골랐을 때만 입력 칸(textarea)을 띄운다.
// 12/10 KHW: 줄마다 상자로 고치는 게 번거롭다(Shift+Enter·Ctrl+Enter) → 글은 섹션 단위 한 덩어리를 문서처럼 고친다.
//   글 줄을 누르면 섹션 제목·표·사진 자리 사이의 글 줄 전체가 한 칸(contentEditable)이 된다. Enter = 줄바꿈,
//   다른 곳을 누르면 반영. 섹션 제목 줄(서버 data-kind="title")과 사진 자리(data-kind="photo")는 한 줄씩 고정.
import {
  type CSSProperties, type ClipboardEvent, type KeyboardEvent, type MouseEvent, type ReactNode,
  useCallback, useEffect, useLayoutEffect, useRef, useState,
} from "react";
import { color } from "../../../components/ui/tokens";
import { getDraftHtml } from "../../../lib/api/b2/drafts";
import type { MailKind } from "../../../lib/types/core";
import {
  type Box, type Grid, type OpResult, MAX_HEADS, addColRight, addHeadRow, addRowBelow, blankCols, deleteCol, deleteRow,
  fillBlanksUp, highlightCells, highlightRow, mergeLeft, mergeUp, moveRow, pasteBlock, unmerge,
} from "./gridOps";
import { type Deco, HL_COLOR, isMarked, markCell, toggleDeco, unmarkCell } from "./highlight";
import type { PasteInfo } from "./DraftEditor";
import { domToText, linkCountIn } from "./domText";
import { fromEditText, linkNames, toEditText } from "./linkEdit";
import {
  CELL_BR, type TableBlock, cleanCell, findTables, insertTableAt, isMergeMark, isUnfitTable, mergeOwners, parseTsv,
  presetsFor, replaceTable, sectionEndPos, setCellText,
} from "./tableText";

const TEXT = {
  loading: "메일 모양을 불러오는 중…",
  loadFail: "메일 모양을 불러오지 못했어요. 잠시 뒤 다시 해 보거나 [🔍 AI 초안과 비교]에서 본문 글로 고쳐 주세요",
  retry: "다시 불러오기",
  guide: "글을 누르면 문서처럼 고쳐요 (Enter 줄바꿈 · 다른 곳 누르면 반영 · Esc 취소) · 표는 칸을 눌러서 · 여러 칸은 Shift+누르기 · 링크 열기는 Ctrl+누르기",
  multiKeys: "Enter 줄바꿈 · 다른 곳 누르면 반영 · Esc 취소",
  linkInfo: (names: string[]) => `🔗 ${names.map((n) => `‘${n}’`).join(", ")}에 원문 링크가 걸려 있어요. 글자를 고쳐도 링크는 그대로 남아요.`,
  askLost: (n: number) => `이렇게 고치면 원문 링크 ${n}개가 빠져요 (링크 글자를 다 지웠거나, 링크 글자와 바깥 글자를 함께 고침).`,
  keepAnyway: "링크 빼고 확정",
  restore: "처음 글로 돌리기",
  saveHint: "[저장]을 눌러야 반영돼요.",
  edited: "고쳤어요.",
  linkDropped: (n: number) => `원문 링크 ${n}개를 빼고 고쳤어요. 되돌리려면 Ctrl+Z.`,
  undo: "↩ 되돌리기 (Ctrl+Z)",
  undoTitle: "방금 고친 것을 한 단계씩 되돌려요(50단계까지). 키보드 Ctrl+Z와 같아요. 입력 칸에 쓰는 중이면 쓰던 글을 처음대로 돌려요.",
  undone: "한 단계 되돌렸어요.",
  undoTyping: "입력 칸에 쓰던 글을 처음대로 돌렸어요.",
  nothingToUndo: "되돌릴 것이 없어요.",
  wait: "메일 모양을 새로 그리는 중이에요. 잠깐 뒤 다시 눌러 주세요.",
  notFound: "그 줄·칸을 메일 모양에서 찾지 못했어요. 한 번 더 눌러 주세요.",
  tableInRange: "표가 있는 곳은 여러 줄로 고를 수 없어 표 앞까지만 골랐어요. 표는 칸을 눌러 고쳐 주세요.",
  rows: { text: "글자·줄", table: "행·열", merge: "칸 합치기" },
  needCell: "표 칸을 눌러 고르면 쓸 수 있어요.",
  photo: "📷 사진 자리",
  photoText: "[사진: 무슨 사진인지 적어 주세요]",
  photoTitle: "글을 고치는 중이면 글자 커서 자리에, 아니면 고른 줄·표 아래에 사진 자리를 넣어요. 메일을 붙여 넣은 뒤 Gmail에서 그 자리에 사진을 넣어 주세요.",
  needLineOrCell: "글 줄이나 표 칸을 눌러 고르면 쓸 수 있어요.",
  rowAdd: "+ 행",
  rowDel: "− 행",
  rowUp: "▲",
  rowUpTitle: "고른 칸이 있는 행을 한 칸 위로 옮겨요",
  rowDown: "▼",
  rowDownTitle: "고른 칸이 있는 행을 한 칸 아래로 옮겨요",
  blankAsk: "엑셀에서 합친 칸은 빈 칸으로 붙어요. 빈 칸을 위 칸과 합칠 열을 골라 주세요:",
  blankCol: (name: string) => `‘${name}’ 열`,
  blankNo: "그대로 두기",
  headAsk: "엑셀 첫 줄이 열 이름인가요?",
  headYes: "첫 줄을 열 이름으로",
  headNo: (names: string) => `${names}로 두기`,
  headDone: "첫 줄을 열 이름으로 바꿨어요.",
  filled: (n: number) => `빈 칸 ${n}개를 위 칸과 합쳤어요.`,
  colAdd: "+ 열",
  colDel: "− 열",
  headAdd: "+ 머리줄",
  mergeUp: "⬆ 위와 합치기",
  mergeLeft: "⬅ 왼쪽과 합치기",
  unmerge: "합친 칸 풀기",
  rowHl: "🖍 행 전체",
  hl: "🖍 형광펜",
  bold: "B",
  underline: "U",
  newTable: "+ 새 표 넣기 ▾",
  newCol: (n: number) => `열 ${n}`,
  pastedCells: (n: number) => `엑셀에서 ${n}행을 고른 칸부터 채웠어요.`,
  tableAdded: (label: string) => `${label}를 넣었어요. 칸을 눌러 채워 주세요.`,
  decoNeedPick: "꾸밀 줄이나 칸을 먼저 눌러 고르세요. 글자 일부만 꾸미려면 입력 칸에서 글자를 고른 뒤 누르세요.",
  done: {
    rowAdd: "행을 넣었어요.",
    rowDel: "행을 지웠어요.",
    rowMove: "행을 옮겼어요.",
    colAdd: "열을 넣었어요. 머리줄 칸을 눌러 열 이름을 고쳐 주세요.",
    colDel: "열을 지웠어요.",
    headAdd: "머리줄을 한 줄 넣었어요.",
    mergeUp: "위 칸과 합쳤어요.",
    mergeLeft: "왼쪽 칸과 합쳤어요.",
    unmerge: "합친 칸을 풀었어요.",
    deco: "꾸몄어요(다시 누르면 풀려요).",
  },
  fixedCols: "부적합 표는 칸이 정해져 있어 열을 넣거나 지우지 않아요.",
};

const HEAD_BG = "#e2efda"; // 서버 send/mail_html.py HEAD_BG와 같은 머리줄 연두색
const HOVER = "#8fb3ff";
const PICK = "#2f6fed";
// 1) 앱 화면용 표 꾸밈(globals.css의 table·th·td: 머리줄 바탕 투명·회색 글자·둥근 모서리)이 메일 모양에 들지 않게 되돌린다.
//    메일 HTML의 칸 꾸밈은 style 속성에 있어 되돌려도 그대로다. 머리줄 바탕만 globals가 !important라 다시 칠한다.
// 2) 메일 모양 위에만 쓰는 표시 (메일에는 안 나감): 누를 수 있는 곳 점선, 고른 곳 파란 테두리
const CSS = `
.mev table,.mev thead,.mev tbody,.mev tr,.mev th,.mev td,.mev a{all:revert}
.mev tbody tr:hover td{all:revert}
.mev th{background-color:${HEAD_BG} !important}
.mev th[bgcolor="${HL_COLOR}"]{background-color:${HL_COLOR} !important}
.mev [data-line]{display:block;cursor:text;border-radius:3px}
.mev [data-line] + br{display:none}
.mev [data-line][data-kind]:hover,.mev td[data-r]:hover,.mev th[data-r]:hover{outline:1px dashed ${HOVER};outline-offset:-1px}
.mev .mev-block{display:block;border-radius:3px}
.mev td[data-r],.mev th[data-r]{cursor:text !important}
.mev .mev-sel{outline:2px solid ${PICK} !important;outline-offset:-2px}
.mev [contenteditable]{outline:2px solid ${PICK} !important;outline-offset:-2px;cursor:text}
.mev.mev-off [data-line],.mev.mev-off td,.mev.mev-off th{cursor:default !important;outline:none !important}
`;

type LineSel = { kind: "line"; from: number; to: number }; // from~to 줄 (여러 줄이면 끌어서 고른 것)
type CellSel = { kind: "cell"; start: number; r: number; c: number; box: Box };
type Sel = LineSel | CellSel;

interface Place { top: number; left: number; width: number; height: number; look: CSSProperties }

interface Editing extends Place {
  sel: Sel;
  inline: HTMLElement | null; // 그 자리에서 고치는 줄·칸 (여러 줄이면 null → 입력 칸)
  orig: string; // 그 자리 고치기 전 모양 (취소·처음 글로)
  links0: number; // 그 자리 고치기 전 링크 수
  src: string; // 고치기 전 글 (링크 주소 포함, 칸 안 줄바꿈·여러 줄은 \n)
  value: string; // 입력 칸 글 (링크는 글자만)
  indents: string[]; // 줄마다 앞 띄우기 (줄일 때)
  marked: boolean; // 칸 전체 형광펜 (칸일 때)
  marked0: boolean; // 열 때 칸 전체 형광펜이었는지
  links: string[]; // 링크가 걸린 글자
  askLost: number; // 링크가 빠지는 고치기라 묻는 중이면 빠지는 수
}

const one = (r: number, c: number): Box => ({ r1: r, r2: r, c1: c, c2: c });
const isErr = (x: OpResult): x is { error: string } => "error" in x;
const isTableLine = (l: string) => l.trimStart().startsWith("|");
const indentOf = (l: string) => l.slice(0, l.length - l.trimStart().length);
const lineStart = (body: string, line: number) => body.split("\n").slice(0, line).reduce((n, l) => n + l.length + 1, 0);
/** 사진 자리 줄 (서버 send/mail_html.py PHOTO와 같은 모양) */
const PHOTO_LINE = /^\[사진(?:\s*:[^\]]*)?\]$/;

const tableAt = (body: string, start: number): TableBlock | undefined => findTables(body).find((t) => t.start === start);
const gridOf = (t: TableBlock): Grid => ({ grid: [t.header, ...t.rows], heads: t.heads });
const putGrid = (body: string, t: TableBlock, g: Grid) => replaceTable(body, t, { header: g.grid[0], rows: g.grid.slice(1), heads: g.heads });
const innerHtml = (doc: string) => new DOMParser().parseFromString(doc, "text/html").body.innerHTML;
// 메일 모양 번호(data-line·data-r·data-c)가 그대로 맞는지 보는 본문 뼈대: 줄 수, 표 줄의 칸 수와 합친 칸 자리.
// 글자만 바뀌면 같고, 줄·행·열을 넣거나 칸을 합치면 달라진다 → 다르면 새 메일 모양이 올 때까지 누르지 않는다
const shape = (b: string) =>
  b.split("\n").map((l) => (isTableLine(l)
    ? l.trim().replace(/^\|+/, "").replace(/\|+$/, "").split("|").map((c) => (isMergeMark(c) ? c.trim() : "x")).join("")
    : "t")).join("\n");
const unchanged = (e: Editing) =>
  (e.inline ? e.inline.innerHTML === e.orig : e.value === toEditText(e.src)) && e.marked === e.marked0;

/** 누른 자리에 글자 커서를 둔다 (못 찾으면 끝에). */
function caretAt(el: HTMLElement, pt?: { x: number; y: number }) {
  const ws = window.getSelection();
  if (!ws) return;
  const hit = pt ? document.caretRangeFromPoint(pt.x, pt.y) : null;
  const r = hit && el.contains(hit.startContainer) ? hit : document.createRange();
  if (r !== hit) {
    r.selectNodeContents(el);
    r.collapse(false);
  }
  ws.removeAllRanges();
  ws.addRange(r);
}

/** 그 자리 고치기를 끝낸다. restore면 고치기 전 모양으로. 글 덩어리를 감쌌던 칸은 풀어 둔다. */
function release(e: Editing, restore: boolean) {
  const el = e.inline;
  if (!el) return;
  el.removeAttribute("contenteditable");
  if (restore) {
    el.innerHTML = e.orig;
    el.style.removeProperty("background-color");
  }
  if (el.classList.contains("mev-block")) {
    const parent = el.parentNode;
    if (parent) {
      while (el.firstChild) parent.insertBefore(el.firstChild, el);
      el.remove();
    }
  }
}

/** 글 줄 요소들(이어진 형제)을 한 칸으로 감싼다. 그 칸을 문서처럼 고친다 (12/10). */
function wrapLines(els: HTMLElement[]): HTMLElement | null {
  const first = els[0];
  const last = els[els.length - 1];
  const parent = first?.parentElement;
  if (!first || !last || !parent || els.some((el) => el.parentElement !== parent)) return null;
  const w = document.createElement("div");
  w.className = "mev-block";
  parent.insertBefore(w, first);
  let n: ChildNode | null = first;
  while (n) {
    const next: ChildNode | null = n.nextSibling;
    w.appendChild(n);
    if (n === last) break;
    n = next;
  }
  return w;
}

/** 감싼 글 덩어리 → 본문 글 (줄마다 \n). 줄 사이 <br>은 메일 모양의 줄 끝이라 건너뛴다. */
function blockText(w: HTMLElement): string {
  const out: string[] = [];
  let loose: Node[] = []; // 브라우저가 줄 밖에 만든 글 (줄을 다 지우고 쓴 경우 등)
  const flush = () => {
    if (loose.length === 0) return;
    const tmp = document.createElement("span");
    loose.forEach((n) => tmp.appendChild(n.cloneNode(true)));
    out.push(domToText(tmp));
    loose = [];
  };
  w.childNodes.forEach((n) => {
    if (n instanceof HTMLElement && n.dataset.line !== undefined) {
      flush();
      out.push(domToText(n));
    } else if (n instanceof HTMLElement && n.tagName === "BR") {
      flush();
    } else {
      loose.push(n);
    }
  });
  flush();
  return out.join("\n");
}

/** 여러 줄 고르기에서 표 줄 앞까지만 (표는 칸으로 고친다). */
function clipLines(body: string, from: number, to: number): { to: number; clipped: boolean } {
  const lines = body.split("\n");
  for (let k = from; k <= to; k += 1) if (isTableLine(lines[k] ?? "")) return { to: k - 1, clipped: true };
  return { to, clipped: false };
}

export function MailEditView({ draftId, kind, body, disabled, height, onChange, onMessage, pasteExcel }: {
  draftId: number;
  kind: MailKind;
  body: string;
  disabled: boolean; // 보낸 메일은 고치지 않는다
  height: number;
  onChange: (next: string, msg: string) => void;
  onMessage: (msg: string) => void;
  pasteExcel: (body: string, pos: number, text: string) => [string, string, PasteInfo | null] | null;
}) {
  const [view, setView] = useState<{ html: string; body: string; ver: number } | null>(null);
  const [failed, setFailed] = useState(false);
  const [sel, setSel] = useState<Sel | null>(null);
  const [edit, setEdit] = useState<Editing | null>(null);
  const [presetOpen, setPresetOpen] = useState(false);
  // 엑셀 붙여넣기 뒤 "빈 칸을 위 칸과 합칠까요?" (옛 [표 고치기]에서 옮김, 12/10). at = 그 표 안 글자 위치
  const [blanks, setBlanks] = useState<{ at: number; from: number; to: number; cols: { j: number; name: string }[] } | null>(null);
  // 엑셀을 새 표로 붙였는데 첫 줄이 열 이름인지 몰라 짐작한 이름을 붙였을 때 묻는다 (12/10). at = 표 첫 줄 번호
  const [headAsk, setHeadAsk] = useState<{ at: number; names: string } | null>(null);
  const [retry, setRetry] = useState(0);
  const pageRef = useRef<HTMLDivElement>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const editorRef = useRef<HTMLDivElement>(null);
  const undo = useRef<string[]>([]);
  const seq = useRef(0);
  const pendingOpen = useRef<Sel | null>(null); // 새 메일 모양이 그려지면 열 입력 칸 (새 줄·Tab 다음 칸·새 표)
  const downInEditor = useRef(false); // 입력 칸 안에서 누르기 시작했는지 (글자를 끌어 고르다 밖에서 떼도 닫지 않게)
  const skipClick = useRef(false); // 여러 줄을 끌어 고른 뒤 따라오는 누르기는 무시
  const expected = useRef(body); // 이 화면이 마지막으로 넘긴 본문 (밖에서 바뀌면 되돌리기 기록을 비운다)
  // 입력 칸 상태는 화면용(edit)과 처리용(editRef)을 같이 둔다: 넣기(commit)가 두 번 불려도(Enter 뒤 blur 등) 한 번만 넣게
  const editRef = useRef<Editing | null>(null);
  const setEditing = useCallback((e: Editing | null) => {
    editRef.current = e;
    setEdit(e);
  }, []);

  // 본문이 바뀌면 메일 모양을 다시 받는다 (빠르게 여러 번 바뀌면 마지막 것만)
  useEffect(() => {
    const id = (seq.current += 1);
    const timer = setTimeout(() => {
      getDraftHtml(draftId, body, true)
        .then((r) => {
          if (id !== seq.current) return;
          setView((v) => ({ html: innerHtml(r.html), body, ver: (v?.ver ?? 0) + 1 }));
          setFailed(false);
        })
        .catch(() => {
          if (id !== seq.current) return;
          setFailed(true);
          pendingOpen.current = null;
        });
    }, 150);
    return () => clearTimeout(timer);
  }, [draftId, body, retry]);

  // [AI 초안 불러오기]·저장 뒤 다시 읽기처럼 밖에서 본문이 바뀌면, 이 화면의 되돌리기 기록은 맞지 않으니 비운다
  useEffect(() => {
    if (body !== expected.current) undo.current = [];
    expected.current = body;
  }, [body]);

  useEffect(() => {
    undo.current = [];
    setSel(null);
    setEditing(null);
    pendingOpen.current = null;
    setBlanks(null);
    setHeadAsk(null);
  }, [draftId, setEditing]);

  /** 본문 바꾸기 (되돌리기 기록을 남긴다). from: 바꾸기 전 본문 (입력 칸을 넣은 바로 뒤 표 동작을 하면 막 넣은 본문). */
  const change = useCallback((next: string, msg: string, from: string = body) => {
    if (next === from) {
      onMessage(msg);
      return;
    }
    undo.current = [...undo.current.slice(-49), from];
    expected.current = next;
    onChange(next, `${msg} ${TEXT.saveHint}`);
  }, [body, onChange, onMessage]);

  const elsOf = useCallback((s: Sel): HTMLElement[] => {
    const page = pageRef.current;
    if (!page) return [];
    if (s.kind === "cell") {
      const el = page.querySelector<HTMLElement>(`table[data-start="${s.start}"] [data-r="${s.r}"][data-c="${s.c}"]`);
      return el ? [el] : [];
    }
    const out: HTMLElement[] = [];
    for (let k = s.from; k <= s.to; k += 1) {
      const el = page.querySelector<HTMLElement>(`[data-line="${k}"]`);
      if (el) out.push(el);
    }
    return out;
  }, []);

  /** 입력 칸 자리와 모양: 그 줄·칸과 같은 자리·크기·글꼴·바탕. */
  const place = useCallback((s: Sel): Place | null => {
    const els = elsOf(s);
    const page = pageRef.current;
    if (els.length === 0 || !page) return null;
    const p = page.getBoundingClientRect();
    const a = els[0].getBoundingClientRect();
    const z = els[els.length - 1].getBoundingClientRect();
    const cs = getComputedStyle(els[0]);
    const bg = cs.backgroundColor === "rgba(0, 0, 0, 0)" || cs.backgroundColor === "transparent" ? "#fff" : cs.backgroundColor;
    const look: CSSProperties = {
      fontFamily: cs.fontFamily, fontSize: cs.fontSize, fontWeight: cs.fontWeight, lineHeight: cs.lineHeight,
      padding: cs.padding, textAlign: cs.textAlign as CSSProperties["textAlign"], color: cs.color, background: bg,
      whiteSpace: "pre-wrap",
    };
    const width = Math.min(p.width, Math.max(a.right, z.right) - Math.min(a.left, z.left));
    return { top: a.top - p.top, left: Math.max(0, Math.min(a.left - p.left, p.width - width)), width, height: z.bottom - a.top, look };
  }, [elsOf]);

  /** 줄·칸 입력 칸 열기. base는 지금 본문(막 고친 뒤면 고친 본문). */
  const open = useCallback((s: Sel, base: string, pt?: { x: number; y: number }) => {
    const at = place(s);
    if (!at) {
      onMessage(TEXT.notFound);
      return;
    }
    let src: string;
    let indents: string[] = [];
    let marked = false;
    if (s.kind === "line") {
      const ls = base.split("\n").slice(s.from, s.to + 1).map((l) => l.replace(/\r$/, ""));
      indents = ls.map(indentOf);
      src = ls.map((l, i) => l.slice(indents[i].length)).join("\n");
    } else {
      const t = tableAt(base, s.start);
      if (!t) return;
      const raw = (gridOf(t).grid[s.r]?.[s.c] ?? "").trim();
      marked = isMarked(raw);
      src = (marked ? unmarkCell(raw) : raw).split(CELL_BR).join("\n");
    }
    setSel(s);
    // 사진 자리 줄은 화면에 상자로 그려지니 글([사진: …])로 고친다.
    // 여러 줄(글 덩어리)은 제목·사진 자리가 섞이지 않았으면 감싸서 그 자리에서 고친다 (12/10)
    const els = elsOf(s);
    let el: HTMLElement | null = null;
    if (s.kind === "cell" || s.from === s.to) el = PHOTO_LINE.test(src.trim()) ? null : els[0] ?? null;
    else if (els.length === s.to - s.from + 1 && els.every((x) => !x.dataset.kind)) el = wrapLines(els);
    if (el) {
      // 한 줄·한 칸: 메일 모양 그대로 그 자리에서 고친다 (글자 위치·줄바꿈이 움직이지 않게)
      const orig = el.innerHTML;
      el.setAttribute("contenteditable", "true");
      el.spellcheck = false;
      setEditing({ sel: s, inline: el, orig, links0: linkCountIn(el), src, value: "", indents, marked, marked0: marked, links: [], askLost: 0, ...at });
      el.focus();
      caretAt(el, pt);
      return;
    }
    setEditing({ sel: s, inline: null, orig: "", links0: 0, src, value: toEditText(src), indents, marked, marked0: marked, links: linkNames(src), askLost: 0, ...at });
  }, [place, elsOf, setEditing, onMessage]);

  // 새 메일 모양이 그려지면: 기다리던 입력 칸을 열고, 열린 입력 칸 자리를 다시 맞춘다
  useLayoutEffect(() => {
    if (!view) return;
    const want = pendingOpen.current;
    if (want && view.body === body) {
      pendingOpen.current = null;
      open(want, body);
      return;
    }
    const e = editRef.current;
    if (e) {
      const at = place(e.sel);
      if (at && (at.top !== e.top || at.left !== e.left || at.width !== e.width || at.height !== e.height)) setEditing({ ...e, ...at });
    }
  }, [view, body, open, place, setEditing]);

  // 고른 줄·칸에 파란 테두리
  useLayoutEffect(() => {
    const page = pageRef.current;
    if (!page) return;
    page.querySelectorAll(".mev-sel").forEach((el) => el.classList.remove("mev-sel"));
    if (!sel) return;
    if (sel.kind === "line") {
      elsOf(sel).filter((el) => el.dataset.kind).forEach((el) => el.classList.add("mev-sel"));
      return;
    }
    const { r1, r2, c1, c2 } = sel.box;
    page.querySelectorAll<HTMLElement>(`table[data-start="${sel.start}"] [data-r]`).forEach((el) => {
      const r = Number(el.dataset.r);
      const c = Number(el.dataset.c);
      if (r >= r1 && r <= r2 && c >= c1 && c <= c2) el.classList.add("mev-sel");
    });
  }, [view, sel, elsOf]);

  useEffect(() => {
    if (!edit) return;
    const ta = taRef.current;
    if (!ta || document.activeElement === ta) return;
    ta.focus();
    ta.setSelectionRange(ta.value.length, ta.value.length);
  }, [edit]);

  // 입력 칸 높이는 글에 맞춰 늘린다 (폭은 칸 그대로)
  useLayoutEffect(() => {
    const ta = taRef.current;
    if (!ta || !edit) return;
    ta.style.height = "auto";
    ta.style.height = `${Math.max(edit.height, ta.scrollHeight)}px`;
  }, [edit]);

  /** 입력 칸 글을 본문에 넣은 결과. */
  function committed(e: Editing): { next: string; lost: number } {
    if (unchanged(e)) return { next: body, lost: 0 };
    const { text, lost } = e.inline
      ? { text: e.inline.classList.contains("mev-block") ? blockText(e.inline) : domToText(e.inline), lost: Math.max(0, e.links0 - linkCountIn(e.inline)) }
      : fromEditText(e.src, e.value);
    if (e.sel.kind === "line") {
      const lines = body.split("\n");
      const last = e.indents.length - 1;
      const base = e.indents.find((x) => x) ?? "";
      // 그 자리 고치기는 화면 띄우기를 글로 읽어 온다 → 그 띄우기를 쓰고, 새로 쓴 줄(띄우기 없음)은 덩어리 띄우기를 붙인다
      const parts = text.split("\n").map((l, i) => {
        if (!l.trim()) return "";
        if (!e.inline) return e.indents[Math.min(i, last)] + l;
        const own = indentOf(l);
        return (own || (i <= last ? e.indents[i] : base)) + l.trimStart();
      });
      lines.splice(e.sel.from, e.sel.to - e.sel.from + 1, ...parts);
      return { next: lines.join("\n"), lost };
    }
    const t = tableAt(body, e.sel.start);
    if (!t) return { next: body, lost };
    let v = cleanCell(text);
    if (e.marked && v) v = markCell(v);
    return { next: setCellText(body, t, e.sel.r, e.sel.c, v), lost };
  }

  /**
   * 입력 칸을 닫으며 고친 글을 넣는다. 결과: 넣은 뒤 본문.
   * 원문 링크가 빠지는 고치기면 넣지 않고 입력 칸에서 묻는다 → null (부른 쪽은 하던 일을 멈춘다). force면 그대로 넣는다.
   */
  function commit(force = false): string | null {
    const e = editRef.current;
    if (!e) return body;
    const { next, lost } = committed(e);
    if (lost > 0 && !force) {
      if (!e.askLost) setEditing({ ...e, askLost: lost });
      requestAnimationFrame(() => (e.inline ?? taRef.current)?.focus());
      return null;
    }
    release(e, false);
    setEditing(null);
    if (next !== body) change(next, lost > 0 ? TEXT.linkDropped(lost) : TEXT.edited);
    // 입력 칸이 사라져도 Ctrl+Z가 듣게 메일 모양 칸으로 (다른 입력 칸이 막 열렸으면 그대로)
    requestAnimationFrame(() => {
      if (!editRef.current && (document.activeElement === document.body || !document.activeElement)) boxRef.current?.focus();
    });
    return next;
  }

  function cancel() {
    if (editRef.current) release(editRef.current, true);
    setEditing(null);
    requestAnimationFrame(() => boxRef.current?.focus());
  }

  /** 다음(앞) 칸: 합쳐진 칸·짧은 행의 없는 칸은 건너뛴다. */
  function nextCell(base: string, s: CellSel, back: boolean): Sel | null {
    const t = tableAt(base, s.start);
    if (!t) return null;
    const g = gridOf(t);
    const owners = mergeOwners(g.grid, g.heads);
    const w = Math.max(...g.grid.map((r) => r.length));
    const pos: [number, number][] = [];
    for (let r = 0; r < g.grid.length; r += 1) for (let c = 0; c < w; c += 1) {
      const o = owners[r]?.[c];
      if (o && o[0] === r && o[1] === c) pos.push([r, c]);
    }
    const k = pos.findIndex(([r, c]) => r === s.r && c === s.c);
    const to = pos[k + (back ? -1 : 1)];
    return to ? { kind: "cell", start: s.start, r: to[0], c: to[1], box: one(to[0], to[1]) } : null;
  }

  /** base 본문에서 다른 줄·칸 입력 칸을 연다 (본문이 바뀌었으면 새 메일 모양을 기다린다). */
  function moveTo(s: Sel | null, base: string, pt?: { x: number; y: number }) {
    if (!s) return;
    setSel(s);
    if (base === body && view?.body === body) open(s, base, pt);
    else pendingOpen.current = s;
  }

  function onEditKey(e: KeyboardEvent<HTMLElement>) {
    if (!edit || e.nativeEvent.isComposing) return; // 한글 조합 중 Enter·Tab은 조합 끝내기로 둔다
    const mod = e.ctrlKey || e.metaKey;
    const key = e.key.toLowerCase();
    if (mod && !e.altKey && !e.shiftKey && (key === "b" || key === "u")) {
      e.preventDefault();
      decorateInEditor(key === "b" ? "**" : "__");
      return;
    }
    if (mod && !e.shiftKey && key === "z" && unchanged(edit)) {
      // 입력 칸에서 아직 고친 게 없으면 Ctrl+Z = 도구 줄 [되돌리기]와 같다 (고친 게 있으면 입력 칸 글자 되돌리기)
      e.preventDefault();
      onUndo();
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      cancel();
      return;
    }
    if (e.key === "Enter" && edit.askLost > 0) {
      e.preventDefault();
      commit(true); // 묻는 중 Enter = 링크 빼고 확정
      return;
    }
    if (e.key === "Enter" && edit.sel.kind === "line") {
      // 글: Enter는 줄바꿈 (문서처럼), Ctrl+Enter는 바로 반영. 다른 곳을 눌러도 반영된다 (12/10)
      if (mod) {
        e.preventDefault();
        commit();
        return;
      }
      if (edit.inline) {
        e.preventDefault();
        document.execCommand("insertLineBreak");
      }
      return;
    }
    if (e.key === "Enter" && e.altKey && edit.sel.kind === "cell") {
      // 칸 안 줄바꿈 (메일에서 줄이 바뀐다)
      e.preventDefault();
      if (edit.inline) {
        document.execCommand("insertLineBreak");
        return;
      }
      const ta = e.currentTarget as HTMLTextAreaElement;
      const v = `${ta.value.slice(0, ta.selectionStart)}\n${ta.value.slice(ta.selectionEnd)}`;
      const at = ta.selectionStart + 1;
      setEditing({ ...edit, value: v });
      requestAnimationFrame(() => ta.setSelectionRange(at, at));
      return;
    }
    if (e.key === "Enter" && !e.altKey) {
      e.preventDefault(); // 칸: Enter = 확정
      commit();
      return;
    }
    if (e.key === "Tab" && edit.sel.kind === "cell") {
      e.preventDefault();
      const s = edit.sel;
      const base = commit();
      if (base === null) return;
      moveTo(nextCell(base, s, e.shiftKey), base);
    }
  }

  function onEditPaste(e: ClipboardEvent<HTMLElement>) {
    if (!edit) return;
    const text = e.clipboardData.getData("text/plain");
    const block = parseTsv(text);
    if (!block) {
      // 그 자리 고치기: 다른 곳 글꼴·색이 따라오지 않게 글자만 붙인다
      if (edit.inline) {
        e.preventDefault();
        document.execCommand("insertText", false, text);
      }
      return; // 입력 칸은 보통 붙여넣기
    }
    e.preventDefault();
    const s = edit.sel;
    const base = commit();
    if (base === null) return;
    if (s.kind === "line") {
      const r = pasteExcel(base, lineStart(base, s.to), text);
      if (r) {
        change(r[0], r[1], base);
        afterNewTable(r[0], r[2]);
      }
      return;
    }
    const t = tableAt(base, s.start);
    if (!t) return;
    const g = pasteBlock(gridOf(t), s.r, s.c, block, isUnfitTable(t.header), TEXT.newCol);
    change(putGrid(base, t, g), TEXT.pastedCells(block.length), base);
    const from = Math.max(s.r, g.heads);
    const to = from + block.length - 1;
    const cols = blankCols(g, from, to, s.c, s.c + Math.max(...block.map((b) => b.length)) - 1);
    setBlanks(cols.length ? { at: s.start, from, to, cols: cols.map((j) => ({ j, name: cleanCell(g.grid[0][j] ?? "") || `${j + 1}열` })) } : null);
  }

  /** 새 표 전체에서 빈 칸이 있는 열을 찾아 묻는다 (첫 본문 행은 위에 합칠 칸이 없어 뺀다). */
  function askBlanks(b: string, at: number) {
    const t = tableAt(b, at);
    if (!t) return;
    const g = gridOf(t);
    const w = Math.max(...g.grid.map((r) => r.length));
    const cols = blankCols(g, g.heads, g.grid.length - 1, 0, w - 1);
    setBlanks(cols.length ? { at, from: g.heads, to: g.grid.length - 1, cols: cols.map((j) => ({ j, name: cleanCell(g.grid[0][j] ?? "") || `${j + 1}열` })) } : null);
  }

  /** 엑셀을 새 표로 붙인 뒤: 열 이름을 짐작했으면 먼저 첫 줄이 열 이름인지 묻고, 아니면 빈 칸을 묻는다. */
  function afterNewTable(next: string, info: PasteInfo | null) {
    if (!info) return;
    const t = tableAt(next, info.start);
    if (info.guessed && t && t.rows.length > 0) {
      setBlanks(null);
      setHeadAsk({ at: info.start, names: t.header.map(cleanCell).slice(0, 2).join(", ") + "…" });
      return;
    }
    askBlanks(next, info.start);
  }

  /** "첫 줄을 열 이름으로": 짐작한 열 이름 줄을 빼고 첫 본문 행을 열 이름으로. */
  function answerHead(yes: boolean) {
    const at = headAsk?.at;
    setHeadAsk(null);
    if (at === undefined) return;
    if (!yes) {
      askBlanks(body, at);
      return;
    }
    const t = tableAt(body, at);
    if (!t || t.rows.length === 0) return;
    const rows = t.rows.slice(1);
    const next = replaceTable(body, t, { header: t.rows[0], rows: rows.length ? rows : [t.rows[0].map(() => "")], heads: 1 });
    change(next, TEXT.headDone);
    askBlanks(next, at);
  }

  /** 붙인 행에서 고른 열의 빈 칸을 위 칸과 합친다. 다른 열이 남아 있으면 계속 묻는다. */
  function fillBlanks(col: number) {
    if (!blanks) return;
    const t = tableAt(body, blanks.at);
    if (!t) {
      setBlanks(null);
      return;
    }
    const g = fillBlanksUp(gridOf(t), blanks.from, blanks.to, col);
    change(putGrid(body, t, g), TEXT.filled(g.n));
    const left = blanks.cols.filter((x) => x.j !== col);
    setBlanks(left.length ? { ...blanks, cols: left } : null);
  }

  /** 입력 칸에서 고른 글자 꾸미기. 고른 글자가 없으면 칸·줄 전체. */
  function decorateInEditor(m: Deco) {
    const cur = editRef.current;
    if (cur?.inline) {
      decorateInline(cur, cur.inline, m);
      return;
    }
    const ta = taRef.current;
    if (!cur || !ta) return;
    const r = toggleDeco(cur.value, ta.selectionStart, ta.selectionEnd, m);
    if (r) {
      const [v, s, en] = r;
      setEditing({ ...cur, value: v, askLost: 0 });
      requestAnimationFrame(() => { ta.focus(); ta.setSelectionRange(s, en); });
      return;
    }
    if (m === "==" && cur.sel.kind === "cell") {
      setEditing({ ...cur, marked: !cur.marked }); // 칸 전체 형광펜
      return;
    }
    const all = toggleDeco(cur.value, 0, cur.value.length, m);
    if (all) setEditing({ ...cur, value: all[0], askLost: 0 });
  }

  /** 그 자리 고치기 꾸미기: 고른 글자만 (안 골랐으면 칸은 칸 전체 형광펜, 줄은 줄 전체). */
  function decorateInline(cur: Editing, el: HTMLElement, m: Deco) {
    const ws = window.getSelection();
    const picked = !!ws && !ws.isCollapsed && ws.rangeCount > 0 && el.contains(ws.getRangeAt(0).commonAncestorContainer);
    if (!picked && m === "==" && cur.sel.kind === "cell") {
      const on = !cur.marked;
      if (on) el.style.setProperty("background-color", HL_COLOR, "important");
      else el.style.setProperty("background-color", el.tagName === "TH" ? HEAD_BG : "transparent", "important");
      setEditing({ ...cur, marked: on });
      return;
    }
    if (!picked && ws) {
      const r = document.createRange();
      r.selectNodeContents(el);
      ws.removeAllRanges();
      ws.addRange(r);
    }
    if (m === "**") document.execCommand("bold");
    else if (m === "__") document.execCommand("underline");
    else {
      const now = String(document.queryCommandValue("hiliteColor") || document.queryCommandValue("backColor"));
      const isOn = /255,\s*255,\s*0|#ffff00/i.test(now);
      document.execCommand("styleWithCSS", false, "true");
      document.execCommand("hiliteColor", false, isOn ? "transparent" : HL_COLOR);
    }
    setEditing({ ...cur, askLost: 0 });
  }

  /** 꾸미기 버튼: 입력 중이면 입력 칸에서, 아니면 고른 줄·칸 전체. */
  function decorate(m: Deco) {
    if (edit) {
      decorateInEditor(m);
      return;
    }
    if (!sel) {
      onMessage(TEXT.decoNeedPick);
      return;
    }
    if (sel.kind === "line") {
      const lines = body.split("\n");
      const from = lineStart(body, sel.from) + indentOf(lines[sel.from] ?? "").length;
      const r = toggleDeco(body, from, lineStart(body, sel.to) + (lines[sel.to] ?? "").length, m);
      if (r) change(r[0], TEXT.done.deco);
      return;
    }
    tableOp((g) => highlightCells(g, sel.box, m), TEXT.done.deco);
  }

  /** 표 동작: 입력 중인 글을 먼저 넣고, 고른 칸의 표에 op를 한다. */
  function tableOp(op: (g: Grid, s: CellSel) => OpResult & { at?: number }, ok: string, after?: (g: Grid & { at?: number }, s: CellSel) => Sel | null) {
    if (!sel || sel.kind !== "cell") return;
    const s = sel;
    const base = commit();
    if (base === null) return;
    const t = tableAt(base, s.start);
    if (!t) return;
    const res = op(gridOf(t), s);
    if (isErr(res)) {
      onMessage(res.error);
      return;
    }
    change(putGrid(base, t, res), ok, base);
    if (after) setSel(after(res, s));
  }

  /** 고른 줄 아래(표 칸을 골랐으면 그 표 바로 아래)에 줄 하나 넣고 그 줄을 연다. */
  function addLineBelow(text?: string) {
    if (!sel) return;
    const s = sel;
    const base = commit();
    if (base === null) return;
    const lines = base.split("\n");
    let at: number;
    if (s.kind === "line") at = s.to + 1;
    else {
      const t = tableAt(base, s.start);
      if (!t) return;
      at = t.end; // 표 끝 다음 줄 (표와 다음 섹션이 붙어 있어도 사이에 줄을 넣을 수 있게, 12/9 KHW)
    }
    const indent = s.kind === "line" ? indentOf(lines[s.to] ?? "") : "   ";
    lines.splice(at, 0, text === undefined ? (s.kind === "line" ? indent : "") : indent + text);
    change(lines.join("\n"), TEXT.edited, base);
    pendingOpen.current = { kind: "line", from: at, to: at };
  }

  /** 사진 자리: 글을 그 자리에서 고치는 중이면 글자 커서 자리에 한 줄로, 아니면 고른 줄·표 아래에. */
  function addPhoto() {
    const cur = editRef.current;
    if (cur?.inline && cur.sel.kind === "line") {
      cur.inline.focus();
      document.execCommand("insertLineBreak");
      document.execCommand("insertText", false, TEXT.photoText);
      document.execCommand("insertLineBreak");
      return;
    }
    addLineBelow(TEXT.photoText);
  }

  function addTable(p: ReturnType<typeof presetsFor>[number]) {
    setPresetOpen(false);
    const base = commit();
    if (base === null) return;
    // 고른 줄·표 다음에, 고른 곳이 없으면 그 표가 들어갈 섹션 끝에, 그것도 없으면 맨 끝에
    let pos = base.length;
    if (sel?.kind === "line") pos = lineStart(base, sel.to);
    else if (sel?.kind === "cell") {
      const t = tableAt(base, sel.start);
      if (t) pos = lineStart(base, t.end - 1);
    } else if (p.section) pos = sectionEndPos(base, p.section) ?? base.length;
    const heads = 1 + (p.subHeads?.length ?? 0);
    const [next, startLine] = insertTableAt(base, pos, p.header, [...(p.subHeads ?? []), p.header.map(() => "")], heads);
    change(next, TEXT.tableAdded(p.label), base);
    pendingOpen.current = { kind: "cell", start: startLine, r: heads, c: 0, box: one(heads, 0) };
  }

  function onUndo() {
    const cur = editRef.current;
    if (cur && !unchanged(cur)) {
      // 입력 중이면 쓰던 글만 처음대로 (되돌리기 기록은 그대로)
      if (cur.inline) {
        cur.inline.innerHTML = cur.orig;
        cur.inline.style.removeProperty("background-color");
        cur.inline.focus();
      }
      setEditing({ ...cur, value: toEditText(cur.src), marked: cur.marked0, askLost: 0 });
      onMessage(TEXT.undoTyping);
      return;
    }
    const prev = undo.current.pop();
    if (cur) release(cur, true);
    setEditing(null);
    if (prev === undefined) {
      onMessage(TEXT.nothingToUndo);
      return;
    }
    setSel(null);
    expected.current = prev;
    onChange(prev, `${TEXT.undone} ${TEXT.saveHint}`);
    requestAnimationFrame(() => boxRef.current?.focus());
  }

  /** 줄 고르기: 여러 줄이면 표 앞까지만. */
  function pickLines(from: number, to: number, pt?: { x: number; y: number }) {
    const clip = clipLines(body, from, to);
    if (clip.clipped) onMessage(TEXT.tableInRange);
    if (clip.to < from) return;
    const base = edit ? commit() : body;
    if (base === null) return;
    moveTo({ kind: "line", from, to: clip.to }, base, pt);
  }

  // 여러 줄을 끌어서 고르면 그 줄들을 한 번에 고친다
  const inEditor = (n: Node | null) => !!n && (!!editorRef.current?.contains(n) || !!editRef.current?.inline?.contains(n));

  function onMouseUp() {
    if (disabled || downInEditor.current) return;
    const ws = window.getSelection();
    if (!ws || ws.isCollapsed || !ws.anchorNode || !ws.focusNode) return;
    const lineOf = (n: Node) => (n instanceof Element ? n : n.parentElement)?.closest<HTMLElement>("[data-line]") ?? null;
    const a = lineOf(ws.anchorNode);
    const f = lineOf(ws.focusNode);
    if (!a || !f || a === f) return; // 한 줄 안이면 누르기(click)가 연다
    skipClick.current = true;
    ws.removeAllRanges();
    if (!fresh) {
      onMessage(TEXT.wait);
      return;
    }
    const la = Number(a.dataset.line);
    const lf = Number(f.dataset.line);
    pickLines(Math.min(la, lf), Math.max(la, lf));
  }

  function onClick(e: MouseEvent<HTMLDivElement>) {
    const target = e.target as HTMLElement;
    if (downInEditor.current || inEditor(target)) {
      downInEditor.current = false;
      return;
    }
    if (skipClick.current) {
      skipClick.current = false;
      return;
    }
    const a = target.closest("a");
    if (a) {
      e.preventDefault(); // 고치는 화면에서는 링크로 넘어가지 않는다
      if (e.ctrlKey || e.metaKey || disabled) {
        window.open(a.href, "_blank", "noopener,noreferrer");
        return;
      }
    }
    if (disabled) return;
    // 줄·행·열이 바뀐 뒤 새 메일 모양이 오기 전에는 번호가 맞지 않아 누르지 않는다
    if (!fresh) {
      if (edit) commit();
      onMessage(TEXT.wait);
      return;
    }
    const lineEl = target.closest<HTMLElement>("[data-line]");
    const cellEl = target.closest<HTMLElement>("td[data-r], th[data-r]");
    const tableEl = cellEl?.closest<HTMLElement>("table[data-start]");
    if (lineEl) {
      const k = Number(lineEl.dataset.line);
      if (e.shiftKey && sel?.kind === "line") {
        // Shift+누르기: 고른 줄부터 여기까지 여러 줄
        pickLines(Math.min(sel.from, k), Math.max(sel.to, k));
        return;
      }
      const b = blockAround(k);
      pickLines(b.from, b.to, { x: e.clientX, y: e.clientY });
      return;
    }
    if (cellEl && tableEl) {
      const r = Number(cellEl.dataset.r);
      const c = Number(cellEl.dataset.c);
      const start = Number(tableEl.dataset.start);
      if (e.shiftKey && sel?.kind === "cell" && sel.start === start) {
        // Shift+누르기: 처음 고른 칸부터 여기까지 네모로 고른다 (입력 칸은 열지 않음)
        if (commit() === null) return;
        setSel({ ...sel, box: { r1: Math.min(sel.r, r), r2: Math.max(sel.r, r), c1: Math.min(sel.c, c), c2: Math.max(sel.c, c) } });
        return;
      }
      const base = edit ? commit() : body;
      if (base === null) return;
      moveTo({ kind: "cell", start, r, c, box: one(r, c) }, base, { x: e.clientX, y: e.clientY });
      return;
    }
    if (edit && commit() === null) return;
    setSel(null);
  }

  /** 누른 글 줄이 든 글 덩어리: 위아래로 이어진 글 줄 (표·섹션 제목·사진 자리에서 끊긴다). 제목·사진 줄은 그 줄 하나. */
  function blockAround(k: number): { from: number; to: number } {
    const page = pageRef.current;
    const free = (n: number) => {
      const el = page?.querySelector<HTMLElement>(`[data-line="${n}"]`);
      return !!el && !el.dataset.kind;
    };
    if (!free(k)) return { from: k, to: k };
    let from = k;
    let to = k;
    while (free(from - 1)) from -= 1;
    while (free(to + 1)) to += 1;
    return { from, to };
  }

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (edit || disabled) return;
    const key = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && key === "z") {
      e.preventDefault();
      onUndo();
    } else if ((e.ctrlKey || e.metaKey) && (key === "b" || key === "u")) {
      e.preventDefault();
      decorate(key === "b" ? "**" : "__");
    } else if (e.key === "Enter" && sel) {
      e.preventDefault();
      if (!fresh) {
        onMessage(TEXT.wait);
        return;
      }
      open(sel.kind === "cell" ? { ...sel, box: one(sel.r, sel.c) } : sel, body);
    } else if (e.key === "Escape") {
      setSel(null);
    }
  }

  const fresh = !view || shape(view.body) === shape(body);
  const cellSel = sel?.kind === "cell" ? sel : null;
  const curTable = cellSel ? tableAt(body, cellSel.start) : undefined;
  const fixedCols = !!curTable && isUnfitTable(curTable.header);
  const presets = presetsFor(kind).filter((p) => !p.section || sectionEndPos(body, p.section) !== null);
  const keep = (e: MouseEvent) => e.preventDefault(); // 도구 버튼을 눌러도 입력 칸 글자 고르기가 풀리지 않게
  const noCell = disabled || !curTable;
  const cellTitle = (t?: string) => (noCell ? TEXT.needCell : t);
  const multiEdit = !edit?.inline && edit?.sel.kind === "line" && edit.sel.to > edit.sel.from;

  const row = (label: string, children: ReactNode, right?: ReactNode) => (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6 }}>
      <span style={{ width: 64, fontSize: 12, color: color.muted }}>{label}</span>
      {children}
      {right && <span style={{ marginLeft: "auto", display: "inline-flex", gap: 6, position: "relative" }}>{right}</span>}
    </div>
  );

  return (
    <div>
      <style>{CSS}</style>
      {/* 도구 줄 3줄: 글자·줄 / 행·열 / 칸 합치기. 고른 것에 맞지 않는 버튼은 잠근다 (줄이 늘었다 줄었다 하지 않게) */}
      <div role="toolbar" aria-label="메일 고치기 도구" style={{ display: "grid", gap: 6, margin: "8px 0 6px" }}>
        {row(TEXT.rows.text, (
          <>
            <button type="button" onMouseDown={keep} disabled={disabled} title="굵게 (Ctrl+B)" onClick={() => decorate("**")} style={{ fontWeight: 700 }}>{TEXT.bold}</button>
            <button type="button" onMouseDown={keep} disabled={disabled} title="밑줄 (Ctrl+U)" onClick={() => decorate("__")} style={{ textDecoration: "underline" }}>{TEXT.underline}</button>
            <button type="button" onMouseDown={keep} disabled={disabled} title="노란 형광펜. 줄·칸을 고르고 누르면 전체, 입력 칸에서 글자를 고르면 그 글자만" onClick={() => decorate("==")} style={{ background: "#fffbcc" }}>{TEXT.hl}</button>
            <span aria-hidden style={{ color: color.border }}>|</span>
            <button type="button" onMouseDown={keep} disabled={disabled || !sel} title={sel ? TEXT.photoTitle : TEXT.needLineOrCell} onClick={addPhoto}>{TEXT.photo}</button>
          </>
        ), (
          <>
            <button type="button" onMouseDown={keep} disabled={disabled} title={TEXT.undoTitle} onClick={onUndo}>{TEXT.undo}</button>
            <button type="button" onMouseDown={keep} aria-haspopup="menu" aria-expanded={presetOpen} disabled={disabled || presets.length === 0} onClick={() => setPresetOpen((v) => !v)}>{TEXT.newTable}</button>
            {presetOpen && (
              <span role="menu" style={{ position: "absolute", right: 0, top: "calc(100% + 4px)", zIndex: 6, display: "grid", gap: 4, padding: 6, minWidth: 180, background: color.surface, border: `1px solid ${color.border}`, borderRadius: 8, boxShadow: "0 6px 20px rgba(30,70,140,.15)" }}>
                {presets.map((p) => (
                  <button key={`${p.label}-${p.header.join("|")}`} type="button" role="menuitem" onMouseDown={keep} onClick={() => addTable(p)}>{p.label}</button>
                ))}
              </span>
            )}
          </>
        ))}
        {row(TEXT.rows.table, (
          <>
            <button type="button" onMouseDown={keep} disabled={noCell} title={cellTitle()} onClick={() => tableOp((g, s) => addRowBelow(g, s.box.r2), TEXT.done.rowAdd, (g, s) => ({ ...s, r: g.at ?? s.r, box: one(g.at ?? s.r, s.c) }))}>{TEXT.rowAdd}</button>
            <button type="button" onMouseDown={keep} disabled={noCell} title={cellTitle()} onClick={() => tableOp((g, s) => deleteRow(g, s.r), TEXT.done.rowDel, () => null)}>{TEXT.rowDel}</button>
            {([[-1, TEXT.rowUp, TEXT.rowUpTitle], [1, TEXT.rowDown, TEXT.rowDownTitle]] as const).map(([dir, label, title]) => (
              <button key={dir} type="button" onMouseDown={keep} disabled={noCell} title={noCell ? cellTitle() : title} aria-label={title}
                onClick={() => tableOp((g, s) => moveRow(g, s.r, dir), TEXT.done.rowMove, (g, s) => ({ ...s, r: g.at ?? s.r, box: one(g.at ?? s.r, s.c) }))}>{label}</button>
            ))}
            <button type="button" onMouseDown={keep} disabled={noCell} title={cellTitle("고른 칸이 있는 행 전체에 형광펜 (다시 누르면 지움)")} onClick={() => tableOp((g, s) => highlightRow(g, s.r), TEXT.done.deco)} style={{ background: noCell ? undefined : "#fffbcc" }}>{TEXT.rowHl}</button>
            <span aria-hidden style={{ color: color.border }}>|</span>
            <button type="button" onMouseDown={keep} disabled={noCell || fixedCols} title={fixedCols ? TEXT.fixedCols : cellTitle()}
              onClick={() => tableOp((g, s) => addColRight(g, s.box.c2, TEXT.newCol(Math.max(...g.grid.map((r) => r.length)) + 1)), TEXT.done.colAdd)}>{TEXT.colAdd}</button>
            <button type="button" onMouseDown={keep} disabled={noCell || fixedCols} title={fixedCols ? TEXT.fixedCols : cellTitle()}
              onClick={() => tableOp((g, s) => deleteCol(g, s.c), TEXT.done.colDel, () => null)}>{TEXT.colDel}</button>
            <span aria-hidden style={{ color: color.border }}>|</span>
            <button type="button" onMouseDown={keep} disabled={noCell || (curTable?.heads ?? 0) >= MAX_HEADS} title={cellTitle()} onClick={() => tableOp((g) => addHeadRow(g), TEXT.done.headAdd)}>{TEXT.headAdd}</button>
          </>
        ))}
        {row(TEXT.rows.merge, (
          <>
            <button type="button" onMouseDown={keep} disabled={noCell} title={cellTitle("고른 칸을 위 칸과 합쳐요 (Shift+누르기로 여러 칸)")} onClick={() => tableOp((g, s) => mergeUp(g, s.box), TEXT.done.mergeUp)}>{TEXT.mergeUp}</button>
            <button type="button" onMouseDown={keep} disabled={noCell} title={cellTitle("고른 칸을 왼쪽 칸과 합쳐요 (Shift+누르기로 여러 칸)")} onClick={() => tableOp((g, s) => mergeLeft(g, s.box), TEXT.done.mergeLeft)}>{TEXT.mergeLeft}</button>
            <button type="button" onMouseDown={keep} disabled={noCell} title={cellTitle()} onClick={() => tableOp((g, s) => unmerge(g, s.box), TEXT.done.unmerge)}>{TEXT.unmerge}</button>
          </>
        ))}
      </div>
      <p style={{ margin: "0 2px 6px", fontSize: 12, color: color.muted }}>{TEXT.guide}</p>
      <div ref={boxRef} tabIndex={0} onKeyDown={onKeyDown} aria-label="메일 모양 (눌러서 고치기)"
        style={{ height, overflow: "auto", border: `1px solid ${color.border}`, borderRadius: 10, background: "#fff", outline: "none" }}>
        {/* 엑셀 붙여넣기 질문: 메일 모양 칸 맨 위에 붙어 있어 스크롤해도 보인다 (12/10) */}
        {(headAsk || blanks) && (
          <div style={{ position: "sticky", top: 0, zIndex: 4, padding: "6px 10px", background: "#fff8d6", borderBottom: `1px solid ${color.warning}` }}>
          {headAsk && (
            <p role="status" style={{ margin: "2px 0", fontSize: 13 }}>
              {TEXT.headAsk}{" "}
              <button type="button" onClick={() => answerHead(true)} style={{ marginRight: 4 }}>{TEXT.headYes}</button>
              <button type="button" onClick={() => answerHead(false)}>{TEXT.headNo(headAsk.names)}</button>
            </p>
          )}
          {blanks && (
            <p role="status" style={{ margin: "2px 0", fontSize: 13 }}>
              {TEXT.blankAsk}{" "}
              {blanks.cols.map((x) => (
                <button key={x.j} type="button" onClick={() => fillBlanks(x.j)} style={{ marginRight: 4 }}>{TEXT.blankCol(x.name)}</button>
              ))}
              <button type="button" onClick={() => setBlanks(null)}>{TEXT.blankNo}</button>
            </p>
          )}
          </div>
        )}
        {failed && !view && (
          <p style={{ padding: 12, color: color.warning }}>
            {TEXT.loadFail} <button type="button" onClick={() => setRetry((n) => n + 1)}>{TEXT.retry}</button>
          </p>
        )}
        {!failed && !view && <p style={{ padding: 12, color: color.muted }}>{TEXT.loading}</p>}
        {view && (
          <div ref={pageRef} className={disabled ? "mev mev-off" : "mev"} onClick={onClick} onMouseUp={onMouseUp}
            onMouseDown={(e) => { downInEditor.current = inEditor(e.target as Node); }}
            onKeyDown={(e) => { if (editRef.current?.inline) onEditKey(e); }}
            onPaste={(e) => { if (editRef.current?.inline) onEditPaste(e); }}
            onBlur={(e) => { if (editRef.current?.inline && e.target === editRef.current.inline) commit(); }}
            style={{ position: "relative", padding: 12 }}>
            {failed && (
              <p style={{ margin: "0 0 8px", color: color.warning }}>
                {TEXT.loadFail} <button type="button" onClick={() => setRetry((n) => n + 1)}>{TEXT.retry}</button>
              </p>
            )}
            {/* 서버가 글자를 모두 막아(escape) 만든 메일 HTML. ver가 바뀔 때마다 새로 그린다 */}
            <div key={view.ver} dangerouslySetInnerHTML={{ __html: view.html }} />
            {edit && (
              <div ref={editorRef} style={{ position: "absolute", top: edit.inline ? edit.top + edit.height : edit.top, left: edit.left, width: Math.max(edit.width, edit.inline ? 320 : 0), zIndex: 3 }}>
                {!edit.inline && <textarea ref={taRef} aria-label={edit.sel.kind === "line" ? "줄 고치기" : "칸 고치기"} value={edit.value}
                  onChange={(e) => setEditing({ ...edit, value: e.target.value, askLost: 0 })}
                  onKeyDown={onEditKey} onPaste={onEditPaste}
                  onBlur={() => { commit(); }}
                  style={{
                    ...edit.look, display: "block", boxSizing: "border-box", width: "100%", minHeight: edit.height, margin: 0,
                    border: 0, borderRadius: 0, outline: `2px solid ${PICK}`, outlineOffset: -2, boxShadow: "none", resize: "none",
                    overflow: "hidden", ...(edit.marked ? { background: HL_COLOR } : {}),
                  }} />}
                {(edit.askLost > 0 || edit.links.length > 0 || multiEdit) && (
                  <div style={{ marginTop: 2, padding: "3px 6px", fontSize: 12, color: edit.askLost > 0 ? color.warning : color.muted, background: color.surface, border: `1px solid ${edit.askLost > 0 ? color.warning : color.border}`, borderRadius: 4, boxShadow: "0 4px 12px rgba(30,70,140,.12)" }}>
                    {edit.askLost > 0 ? (
                      <>
                        {TEXT.askLost(edit.askLost)}{" "}
                        <button type="button" onMouseDown={keep} onClick={() => commit(true)}>{TEXT.keepAnyway}</button>{" "}
                        <button type="button" onMouseDown={keep} onClick={() => {
                          if (edit.inline) {
                            edit.inline.innerHTML = edit.orig;
                            edit.inline.focus();
                          }
                          setEditing({ ...edit, value: toEditText(edit.src), askLost: 0 });
                          (edit.inline ?? taRef.current)?.focus();
                        }}>{TEXT.restore}</button>
                      </>
                    ) : (
                      <>
                        {edit.links.length > 0 && <div>{TEXT.linkInfo(edit.links)}</div>}
                        {multiEdit && <div>{TEXT.multiKeys}</div>}
                      </>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
