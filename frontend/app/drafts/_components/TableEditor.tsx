"use client";
// B2-04 [표 고치기]·[새 표 넣기] (KHW, 12/3 담당자 피드백: 세로줄로 표 만들기가 너무 어렵다).
// 본문 속 표를 엑셀처럼 칸(셀)으로 보여 주고, 고친 결과를 다시 `| 칸 |` 줄로 본문에 써 넣는다.
// 엑셀처럼: 위에 A·B·C 열 머리, 왼쪽에 행 번호, 칸을 눌러 고르고 위 버튼으로 행·열을 넣고 지운다.
// Enter는 아래 칸, Tab은 오른쪽 칸. 엑셀에서 복사한 칸은 고른 칸부터 그대로 붙는다.
// 본문만 바꾸므로 [저장]을 눌러야 반영되고, [복사]·[메일 모양 보기]도 그대로 쓴다.
import { type ClipboardEvent, type CSSProperties, type DragEvent, type KeyboardEvent, type MouseEvent as ReactMouseEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { color } from "../../../components/ui/tokens";
import { HL_COLOR, isMarked, markCell, unmarkCell } from "./highlight";
import { HelpTip } from "./HelpTip";
import type { MailKind } from "../../../lib/types/core";
import { CELL_BR, LEFT, type TableBlock, UP, findTables, insertTableAt, isMergeMark, isUnfitTable, lineAt, mergeOwners, parseTsv, presetsFor, replaceTable, resolveMerges, sectionAt, sectionEndPos } from "./tableText";
// 칸 합치기(12/4 KHW, 과거 메일 2·8번): 칸을 고르고(Shift+클릭으로 여러 칸) [위와 합치기]·[왼쪽과 합치기].
// 본문에는 "^"(위 칸과)·"<"(왼쪽 칸과)로 적히고, 창에서는 회색 "합침" 칸으로 보인다. 진짜 모양은 [메일 모양 보기].
// 행을 끌어 옮기면 그 행의 합침은 풀리고 값이 채워진다. 합친 덩어리의 맨 위 행을 지우면 다음 행이 값을 물려받는다.

const TEXT = {
  edit: "표 고치기",
  close: "✕ 닫기",
  closeTitle: "표 고치기 닫기",
  closeDirty: "본문에 적용하지 않은 수정이 있어요. 닫으면 없어져요. 닫을까요?",
  insert: "+ 새 표 넣기…",
  groupRows: "행·열",
  groupMerge: "칸 합치기",
  blankAsk: "엑셀에서 합친 칸은 빈 칸으로 붙어요. 빈 칸을 위 칸과 합칠 열을 골라 주세요:",
  blankCol: (col: string, name: string) => `${col}열 ${name}`,
  blankNo: "그대로 두기",
  mergeUp: "⬆ 위와",
  mergeUpTitle: "고른 칸을 바로 위 칸과 합쳐요. Shift+클릭으로 같은 열 여러 칸을 고르면 맨 위 칸 하나로 합쳐요.",
  mergeLeft: "⬅ 왼쪽과",
  mergeLeftTitle: "고른 칸을 바로 왼쪽 칸과 합쳐요. Shift+클릭으로 같은 행 여러 칸을 고르면 맨 왼쪽 칸 하나로 합쳐요.",
  unmerge: "풀기",
  unmergeTitle: "고른 칸이 들어 있는 합친 칸을 풀어요 (합쳐졌던 칸은 빈 칸이 돼요)",
  addHead: "+ 머리줄 한 줄",
  addHeadTitle: "열 이름 행을 한 줄 더 만들어요 (예: '검사 대상' 아래 '분류 | 품목명')",
  mergedUp: "↑ 위와 합침",
  mergedLeft: "← 왼쪽과 합침",
  noTarget: "합칠 칸 없음",
  cantUp: "맨 위 행·본문 첫 행은 위와 합칠 수 없어요 (머리줄과 본문은 합치지 않아요).",
  cantLeft: "맨 왼쪽 열은 왼쪽과 합칠 수 없어요.",
  merged: "칸을 합쳤어요. [본문에 적용] 뒤 [메일 모양 보기]로 확인해 주세요.",
  unmerged: "합침을 풀었어요.",
  filled: (n: number) => `빈 칸 ${n}개를 위 칸과 합쳤어요.`,
  headRowN: (n: number) => `열 이름 ${n}`,
  range: (n: number) => ` (Shift+클릭으로 ${n}칸 고름)`,
  noTable: "본문에 표가 없어요. [새 표 넣기]로 표를 만들어 주세요.",
  pick: "이 메일의 표",
  noSection: "섹션 밖",
  rows: (n: number) => `${n}건`,
  headRow: "열 이름",
  addRow: "+ 행 추가",
  addCol: "+ 열 추가",
  delRow: "행 지우기",
  delCol: "열 지우기",
  rowHighlight: "🖍 행 형광펜",
  rowHighlightTitle: "고른 행 전체에 노란 형광펜 (다시 누르면 지움)",
  drag: "끌어서 행 옮기기 (Alt+↑/↓로 한 칸씩)",
  apply: "본문에 적용",
  applied: "표를 본문에 적용했어요. [저장]을 눌러야 초안에 반영돼요.",
  inserted: "새 표를 넣었어요. 칸을 채운 뒤 [본문에 적용]을 눌러 주세요.",
  noPreset: "넣을 수 있는 표 없음",
  noPresetTitle: "이 메일에는 부적합·검사지시 섹션이 없어요 (내용이 없어 빠진 섹션의 표는 넣을 수 없어요)",
  outOfSync: "본문이 바뀌었어요. 창에서 고친 내용은 아직 본문에 없어요. [본문에 적용]으로 넣거나 [본문 기준으로 다시 읽기]를 눌러 주세요.",
  reload: "본문 기준으로 다시 읽기",
  lost: "본문이 바뀌어 이 표를 찾지 못했어요. [표 고치기]를 다시 눌러 주세요.",
  selected: (r: string, c: string) => `고른 칸: ${r} ${c}열`,
  noSelect: "칸을 먼저 눌러 고르세요",
  foodHint: "[제품구분] 제품명 (예: [가공식품] 냉동새우살)",
  newCol: (n: number) => `열 ${n}`,
  resize: "끌어서 열 너비 조절 · 두 번 누르면 글 길이에 맞춤",
};

// 엑셀 비슷한 색 (초록 테두리 = 고른 칸)
const GRID = "#d0d7de";
const BAND = "#f3f4f6"; // A·B·C 열 머리, 행 번호
const HEAD_BG = "#e8f0fe"; // 열 이름 행
const PICK = "#217346"; // 고른 칸 테두리 (엑셀 초록)

const colName = (c: number) => {
  let n = c + 1;
  let s = "";
  while (n > 0) {
    const m = (n - 1) % 26;
    s = String.fromCharCode(65 + m) + s;
    n = Math.floor((n - 1) / 26);
  }
  return s;
};

// 이 메일 안 표 이름: "표 1 · 1. 수입식품 부적합 내역 (3건)"
const label = (t: TableBlock, k: number) =>
  `표 ${k + 1} · ${t.section ?? TEXT.noSection} (${TEXT.rows(t.rows.length - (t.heads - 1))})`;
const MERGED_BG = "#eef0f3"; // 다른 칸에 합쳐진 칸
const RANGE_BG = "#e6f4ea"; // Shift+클릭으로 고른 칸들
const MAX_HEADS = 3;
// 버튼 줄 묶음 (12/4 KHW: 버튼이 섞여 헷갈리지 않게)
const GROUP: CSSProperties = { display: "inline-flex", alignItems: "center", gap: 4, paddingRight: 8, borderRight: "1px solid #d0d7de" };
const GROUP_LABEL: CSSProperties = { fontSize: 12, color: "#6b7a90", marginRight: 2 };
const SMALL: CSSProperties = { fontSize: 12, padding: "2px 8px" };

const BAND_CELL: CSSProperties = {
  background: BAND,
  border: `1px solid ${GRID}`,
  color: color.muted,
  fontSize: 12,
  fontWeight: 400,
  textAlign: "center",
  padding: "2px 6px",
  userSelect: "none",
};

type Sel = { r: number; c: number; to?: { r: number; c: number } } | null; // r = -1 이면 열 이름 행, to = Shift+클릭 끝 칸

// 열 너비 (엑셀처럼 열 머리 오른쪽 끝을 끌어 조절, 두 번 누르면 글 길이에 맞춤)
const MIN_W = 70;
const MAX_FIT = 640; // 두 번 눌러 맞출 때 최대
const DEFAULT_MAX = 260; // 처음 열 때 최대 (너무 넓으면 한눈에 안 보여서)
/** 글 길이로 대략 잰 너비(px). 한글·한자는 넓게, 영문·숫자는 좁게 센다. */
function textWidth(text: string, bold = false): number {
  let w = 0;
  for (const ch of text) w += ch.charCodeAt(0) > 0x2e80 ? 13.5 : 7.6;
  return Math.ceil(w * (bold ? 1.08 : 1)) + 18;
}

/** 표 → 고치기 창에서 쓰는 모양 (행마다 열 수를 머리행에 맞춤). */
function snapshot(t: TableBlock | undefined): { header: string[]; rows: string[][]; heads: number } {
  if (!t) return { header: [], rows: [], heads: 1 };
  return { header: [...t.header], rows: t.rows.map((r) => Array.from({ length: t.header.length }, (_, c) => r[c] ?? "")), heads: t.heads };
}
const keyOf = (header: string[], rows: string[][], heads: number) => JSON.stringify([header, rows, heads]);

export function TableEditor({ kind, body, getCursor, onChange, onReveal, disabled, tools }: {
  kind: MailKind; // 담당자용·고객사 메일에 따라 [새 표 넣기] 종류가 다르다
  body: string;
  getCursor: () => number | null; // 본문에 커서를 둔 적이 없으면 null
  onChange: (nextBody: string, message: string) => void;
  onReveal: (lines: [number, number] | null) => void; // 고른 표의 본문 줄 범위 → 본문을 그 위치로 스크롤·파랑 표시
  disabled?: boolean;
  tools?: ReactNode; // 본문 도구 (형광펜 등): [새 표 넣기] 옆에 둔다
}) {
  const [open, setOpen] = useState(false);
  const [idx, setIdx] = useState(0);
  const [header, setHeader] = useState<string[]>([]);
  const [rows, setRows] = useState<string[][]>([]);
  const [heads, setHeads] = useState(1); // 머리줄 수. rows의 앞 heads-1 줄은 둘째·셋째 머리줄
  // 엑셀에서 붙여 넣은 줄(grid 번호 from~to) 중 빈 칸이 있는 열 → 표 아래에 "위 칸과 합칠까요?" 안내
  const [blanks, setBlanks] = useState<{ from: number; to: number; cols: number[] } | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [sel, setSel] = useState<Sel>(null);
  const [widths, setWidths] = useState<(number | null)[]>([]); // null = 아직 안 고침(글 길이로 정함)
  const gridRef = useRef<HTMLDivElement>(null);
  const tables = findTables(body);
  // 마지막으로 본문과 맞춘 표 모양. 창에서 고친 게 없으면(= 이것과 같으면) 본문이 바뀔 때 창도 따라 바꾼다.
  const syncedRef = useRef("");
  const fixedCols = isUnfitTable(header);
  const dirty = keyOf(header, rows, heads) !== syncedRef.current;

  // 머리줄부터 모든 줄 (grid[0] = 첫 머리줄). 창의 행 번호 r(열 이름 첫 줄 = -1) → grid 번호 g(r)
  const grid = [header, ...rows];
  const g = (r: number) => r + 1;
  const owners = mergeOwners(grid, heads);
  const isHeadRow = (r: number) => g(r) < heads;
  /** 다른 칸에 합쳐진 칸인지 (창에서 회색으로 보인다) */
  const covered = (r: number, c: number) => {
    const o = owners[g(r)]?.[c];
    return !!o && (o[0] !== g(r) || o[1] !== c);
  };
  const rowNo = (r: number) => r - (heads - 1) + 1; // 본문 행 번호 (1부터)
  function setGrid(next: string[][], nextHeads = heads) {
    setHeader(next[0]);
    setRows(next.slice(1));
    setHeads(Math.max(1, Math.min(nextHeads, next.length)));
  }

  function load(k: number, from: TableBlock[] = tables, reveal = true) {
    const t = from[k];
    const snap = snapshot(t);
    setIdx(Math.max(0, k));
    setHeader(snap.header);
    setRows(snap.rows);
    setHeads(snap.heads);
    syncedRef.current = keyOf(snap.header, snap.rows, snap.heads);
    setNote(null);
    setBlanks(null);
    if (reveal) {
      setSel(null);
      setWidths([]);
      onReveal(t ? [t.start, t.end] : null);
    }
  }

  // 본문을 직접 고치면(행 지우기 등) 창의 표도 본문 기준으로 다시 읽는다.
  // 창에서 고치고 아직 [본문에 적용]하지 않은 게 있으면 덮어쓰지 않고 안내만 한다.
  useEffect(() => {
    if (!open) return;
    const k = Math.min(idx, tables.length - 1);
    const snap = snapshot(tables[k]);
    if (keyOf(snap.header, snap.rows, snap.heads) === syncedRef.current) return;
    if (dirty) setNote(TEXT.outOfSync);
    else load(k, tables, false);
    // 본문이 바뀔 때만 확인한다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [body]);

  // 이 메일에 있는 섹션의 표만 고를 수 있다 (예: 부적합이 없는 고객사 메일에는 부적합 표가 안 보임)
  const presets = presetsFor(kind).filter((p) => !p.section || sectionEndPos(body, p.section) !== null);

  const fitWidth = (c: number) =>
    Math.min(MAX_FIT, Math.max(MIN_W, textWidth(header[c] ?? "", true), ...rows.map((r) => textWidth(r[c] ?? ""))));
  const colWidth = (c: number) => widths[c] ?? Math.min(DEFAULT_MAX, fitWidth(c));

  // 열 머리 오른쪽 끝 손잡이를 끌면 그 열 너비가 바뀐다
  function startResize(e: ReactMouseEvent, c: number) {
    e.preventDefault();
    const startX = e.clientX;
    const startW = colWidth(c);
    const move = (ev: MouseEvent) => {
      const w = Math.max(MIN_W, Math.round(startW + ev.clientX - startX));
      setWidths((old) => {
        const next = [...old];
        next[c] = w;
        return next;
      });
    };
    const up = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
      document.body.style.cursor = "";
    };
    document.body.style.cursor = "col-resize";
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  }
  // 손잡이를 두 번 누르면 그 열의 가장 긴 글에 맞춘다 (엑셀과 같음)
  const autoFit = (c: number) =>
    setWidths((old) => {
      const next = [...old];
      next[c] = fitWidth(c);
      return next;
    });

  function toggle() {
    if (open) {
      if (dirty && !window.confirm(TEXT.closeDirty)) return;
      onReveal(null);
    } else {
      // 본문에서 커서가 있는 표를 먼저 연다 (없으면 첫 표)
      const line = lineAt(body, getCursor() ?? 0);
      load(Math.max(0, tables.findIndex((t) => line >= t.start && line < t.end)));
    }
    setOpen(!open);
  }

  function insert(pick: number) {
    const p = presets[pick];
    if (!p) return;
    // 넣는 자리:
    //  - 부적합·검사지시 표: 늘 제 섹션 안. 커서가 그 섹션 안이면 커서 줄 아래, 아니면 그 섹션 끝(고정 끝 문장 위)
    //  - 섹션이 없는 표: 커서 줄 아래 (커서가 없거나 본문 맨 끝이면 맨 끝)
    //  - 섹션이 이 메일에 없는 표는 목록에서 이미 빠져 있다
    const cur = getCursor();
    const picked = cur !== null && cur < body.trimEnd().length ? cur : null;
    const sectionEnd = p.section ? sectionEndPos(body, p.section) : null;
    const inSection = picked !== null && !!p.section && !!sectionAt(body, picked)?.includes(p.section);
    const pos = (inSection ? picked : sectionEnd) ?? picked ?? body.length;
    const [next, startLine] = insertTableAt(body, pos, p.header, [...(p.subHeads ?? []), p.header.map(() => "")], 1 + (p.subHeads?.length ?? 0));
    const after = findTables(next);
    const k = Math.max(0, after.findIndex((t) => t.start === startLine));
    onChange(next, TEXT.inserted);
    load(k, after);
    setOpen(true);
  }

  function apply() {
    const t = tables[idx];
    if (!t) {
      setNote(TEXT.lost);
      return;
    }
    const next = replaceTable(body, t, { header, rows, heads });
    const now = findTables(next)[idx];
    // 본문에 들어간 모양(칸 정리 뒤)으로 창도 맞춘다
    const snap = snapshot(now);
    setHeader(snap.header);
    setRows(snap.rows);
    setHeads(snap.heads);
    syncedRef.current = keyOf(snap.header, snap.rows, snap.heads);
    onChange(next, TEXT.applied);
    setNote(TEXT.applied);
    onReveal(now ? [now.start, now.end] : null);
  }

  function focusCell(r: number, c: number) {
    // 새 행·열이 그려진 다음에 옮긴다
    setTimeout(() => {
      const el = gridRef.current?.querySelector<HTMLInputElement>(`input[data-r="${r}"][data-c="${c}"]`);
      el?.focus();
    }, 0);
  }

  const setCell = (r: number, c: number, v: string) => {
    if (r < 0) setHeader((old) => old.map((x, j) => (j === c ? v : x)));
    else setRows((old) => old.map((row, i) => (i === r ? row.map((x, j) => (j === c ? v : x)) : row)));
  };

  function addRow() {
    // 고른 칸이 있으면 그 행 바로 아래, 없으면 맨 아래에 넣는다
    const at = Math.max(heads - 1, sel && sel.r >= 0 ? sel.r + 1 : rows.length); // 머리줄 사이에는 넣지 않는다
    setRows((old) => [...old.slice(0, at), header.map(() => ""), ...old.slice(at)]);
    setSel({ r: at, c: sel?.c ?? 0 });
    focusCell(at, sel?.c ?? 0);
  }
  function addCol() {
    // 고른 칸이 있으면 그 열 바로 오른쪽, 없으면 맨 오른쪽에 넣는다
    const at = sel ? sel.c + 1 : header.length;
    setHeader((h) => [...h.slice(0, at), TEXT.newCol(h.length + 1), ...h.slice(at)]);
    setRows((old) => old.map((row) => [...row.slice(0, at), "", ...row.slice(at)]));
    setWidths((old) => [...old.slice(0, at), null, ...old.slice(at)]);
    setSel({ r: -1, c: at });
    focusCell(-1, at);
  }
  function delRow() {
    if (!sel || sel.r < 0) return;
    const G = grid.map((row) => [...row]);
    const res = resolveMerges(grid, heads);
    const d = g(sel.r);
    // 합친 덩어리의 맨 위 행을 지우면 바로 아래 행이 그 값을 물려받는다
    if (d + 1 < G.length) G[d + 1] = G[d + 1].map((v, j) => (v.trim() === UP && (G[d][j] ?? "").trim() !== UP ? res[d + 1][j] : v));
    G.splice(d, 1);
    setGrid(G, d < heads ? heads - 1 : heads);
    setSel(null);
  }
  function delCol() {
    if (!sel || header.length <= 1) return;
    setHeader((h) => h.filter((_, j) => j !== sel.c));
    setRows((old) => old.map((row) => row.filter((_, j) => j !== sel.c)));
    setWidths((old) => old.filter((_, j) => j !== sel.c));
    setSel(null);
  }
  /** 고른 행 전체 형광펜: 모든 칸이 칠해져 있으면 지우고, 아니면 모두 칠한다 (빈 칸도). */
  function rowHighlight() {
    if (!sel || sel.r < 0) return;
    setRows((old) => old.map((row, r) => {
      if (r !== sel.r) return row;
      // 합친 칸 기호(^ <)는 칠하지 않는다 (==^==가 되면 합침이 깨진다)
      const on = !row.filter((c) => !isMergeMark(c)).every((c) => isMarked(c));
      return row.map((c) => (isMergeMark(c) ? c : on ? markCell(c) : unmarkCell(c)));
    }));
  }

  /**
   * from 행을 빼서 to 자리(옮긴 뒤 번호)에 넣는다. 고른 칸도 따라간다. 머리줄은 옮기지 않는다.
   * 합친 칸이 몰래 다른 행과 붙지 않게: 옮긴 행·빠진 자리 아래 행·들어간 자리 아래 행의 "^"는 값으로 바꾼다.
   */
  function moveRowTo(from: number, to: number) {
    const first = heads - 1; // 본문 첫 행 (rows 번호)
    if (from < first || from >= rows.length) return;
    const dest = Math.max(first, Math.min(rows.length - 1, to));
    if (dest === from) return;
    const res = resolveMerges(grid, heads);
    const fill = (i: number, only?: (j: number) => boolean) =>
      grid[i].map((v, j) => (v.trim() === UP && (!only || only(j)) ? res[i][j] : v));
    const f = g(from);
    const items = grid.map((row, i) => ({ row, i }));
    // 빠진 자리 아래 행: 옮긴 행이 덩어리 맨 위였던 칸만 값을 물려받는다
    if (f + 1 < grid.length) items[f + 1] = { row: fill(f + 1, (j) => (grid[f][j] ?? "").trim() !== UP), i: f + 1 };
    const [moved] = items.splice(f, 1);
    items.splice(g(dest), 0, { row: fill(moved.i), i: moved.i });
    // 들어간 자리 아래 행의 "^"가 옮긴 행과 합쳐지지 않게
    const below = g(dest) + 1;
    if (below < items.length) items[below] = { row: fill(items[below].i), i: items[below].i };
    setGrid(items.map((x) => x.row));
    const c = sel?.c ?? 0;
    setSel({ r: dest, c });
    focusCell(dest, c);
  }

  // ---- 칸 합치기 ----
  /** 고른 칸들의 범위 (Shift+클릭 없으면 칸 하나). */
  function range(): { r1: number; r2: number; c1: number; c2: number } | null {
    if (!sel) return null;
    const to = sel.to ?? sel;
    return { r1: Math.min(sel.r, to.r), r2: Math.max(sel.r, to.r), c1: Math.min(sel.c, to.c), c2: Math.max(sel.c, to.c) };
  }
  function mergeUp() {
    const x = range();
    if (!x) return;
    const top = x.r1 === x.r2 ? x.r1 : x.r1 + 1; // 여러 행이면 맨 위 칸은 남긴다
    // 열 이름 첫 줄, 본문 첫 행(머리줄과 본문 사이)은 위와 합칠 수 없다
    if (g(top) === 0 || (g(x.r1) < heads && g(x.r2) >= heads) || g(top) === heads) {
      setNote(TEXT.cantUp);
      return;
    }
    const G = grid.map((row) => [...row]);
    for (let r = top; r <= x.r2; r += 1) for (let c = x.c1; c <= x.c2; c += 1) G[g(r)][c] = UP;
    setGrid(G);
    setNote(TEXT.merged);
  }
  function mergeLeft() {
    const x = range();
    if (!x) return;
    const left = x.c1 === x.c2 ? x.c1 : x.c1 + 1;
    if (left === 0) {
      setNote(TEXT.cantLeft);
      return;
    }
    const G = grid.map((row) => [...row]);
    for (let r = x.r1; r <= x.r2; r += 1) for (let c = left; c <= x.c2; c += 1) G[g(r)][c] = LEFT;
    setGrid(G);
    setNote(TEXT.merged);
  }
  /** 고른 칸이 들어 있는 합친 칸을 모두 푼다: 주인 칸만 남기고 합쳐졌던 칸은 빈 칸. */
  function unmerge() {
    const x = range();
    if (!x) return;
    const picked = new Set<string>();
    for (let r = x.r1; r <= x.r2; r += 1) for (let c = x.c1; c <= x.c2; c += 1) picked.add(String(owners[g(r)]?.[c]));
    const G = grid.map((row, i) => row.map((v, j) => (isMergeMark(v) && picked.has(String(owners[i][j])) ? "" : v)));
    setGrid(G);
    setNote(TEXT.unmerged);
  }
  /** 엑셀에서 붙여 넣은 줄들(grid 번호 from~to) 중 col 열의 빈 칸을 모두 위 칸과 합친다. */
  function fillBlanks(col: number) {
    if (!blanks) return;
    let n = 0;
    const G = grid.map((row, i) => row.map((v, j) => {
      if (j !== col || i <= blanks.from || i > blanks.to || i <= heads || v.trim() !== "") return v;
      n += 1;
      return UP;
    }));
    setGrid(G);
    const left = blanks.cols.filter((c) => c !== col);
    setBlanks(left.length ? { ...blanks, cols: left } : null);
    setNote(TEXT.filled(n));
  }
  /** 머리줄 아래에 빈 머리줄 한 줄. */
  function addHead() {
    if (heads >= MAX_HEADS) return;
    const G = grid.map((row) => [...row]);
    G.splice(heads, 0, header.map(() => ""));
    setGrid(G, heads + 1);
    setSel({ r: heads - 1, c: 0 });
    focusCell(heads - 1, 0);
  }

  // 행 번호를 끌어 옮기기: 끄는 동안 놓을 자리(행 사이)에 초록 선을 보여 준다
  const [dragFrom, setDragFrom] = useState<number | null>(null);
  const [dropGap, setDropGap] = useState<number | null>(null); // 0 = 1행 위, rows.length = 맨 아래
  function onDragOverRow(e: DragEvent<HTMLTableRowElement>, r: number) {
    if (dragFrom === null) return;
    e.preventDefault();
    const box = e.currentTarget.getBoundingClientRect();
    setDropGap(Math.max(heads - 1, e.clientY < box.top + box.height / 2 ? r : r + 1)); // 머리줄 위로는 못 놓는다
  }
  function onDropRow(e: DragEvent<HTMLTableRowElement>) {
    e.preventDefault();
    if (dragFrom !== null && dropGap !== null) moveRowTo(dragFrom, dropGap > dragFrom ? dropGap - 1 : dropGap);
    setDragFrom(null);
    setDropGap(null);
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>, r: number, c: number) {
    // Alt+Enter: 칸 안 줄바꿈 (엑셀과 같음). 본문에는 " // "로 들어가고 메일에서 줄이 바뀐다
    if (e.altKey && e.key === "Enter") {
      e.preventDefault();
      const el = e.currentTarget;
      const v = covered(r, c) ? "" : el.value;
      const a = el.selectionStart ?? v.length;
      const b = el.selectionEnd ?? a;
      setCell(r, c, v.slice(0, a) + CELL_BR + v.slice(b));
      setTimeout(() => el.setSelectionRange(a + CELL_BR.length, a + CELL_BR.length), 0);
      return;
    }
    // Alt+↑/↓: 이 행을 한 칸 위·아래로
    if (e.altKey && r >= 0 && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
      e.preventDefault();
      moveRowTo(r, r + (e.key === "ArrowUp" ? -1 : 1));
      return;
    }
    if (e.key === "Enter" || e.key === "ArrowDown") {
      e.preventDefault();
      if (r + 1 < rows.length) focusCell(r + 1, c);
      else if (e.key === "Enter") {
        // 마지막 행에서 Enter → 새 행
        setRows((old) => [...old, header.map(() => "")]);
        focusCell(rows.length, c);
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (r > -1) focusCell(r - 1, c);
    }
  }

  // 엑셀에서 여러 칸을 복사해 칸에 붙이면, 고른 칸부터 오른쪽·아래로 채운다 (모자라면 행·열을 늘린다)
  function onPaste(e: ClipboardEvent<HTMLInputElement>, r: number, c: number) {
    const block = parseTsv(e.clipboardData.getData("text/plain"));
    if (!block || (block.length === 1 && block[0].length === 1)) return; // 칸 하나는 보통 붙여넣기
    e.preventDefault();
    const needCols = c + Math.max(...block.map((b) => b.length));
    const h = [...header];
    while (!fixedCols && h.length < needCols) h.push(TEXT.newCol(h.length + 1)); // 부적합 표는 넘치는 칸을 버린다
    const all = [h, ...rows.map((row) => [...row, ...Array<string>(h.length - row.length).fill("")])];
    const start = r + 1; // all[0]은 열 이름 행
    block.forEach((vals, i) => {
      while (all.length <= start + i) all.push(h.map(() => ""));
      vals.forEach((v, j) => {
        if (c + j < h.length) all[start + i][c + j] = v;
      });
    });
    setHeader(all[0]);
    setRows(all.slice(1));
    // 엑셀의 합친 칸은 맨 위 칸에만 글자가 오고 나머지는 빈 칸으로 붙는다 → 빈 칸이 있는 열을 알려 주고 고르게 한다
    const to = start + block.length - 1;
    const cols: number[] = [];
    for (let j = c; j < Math.min(h.length, c + Math.max(...block.map((b) => b.length))); j += 1) {
      if (all.some((row, i) => i > start && i <= to && i > heads && (row[j] ?? "").trim() === "")) cols.push(j);
    }
    setBlanks(cols.length ? { from: start, to, cols } : null);
  }

  // 끌어 옮길 때 놓을 자리: 그 행 위(맨 아래면 마지막 행 밑)에 초록 선
  const dropLine = (r: number): string | undefined => {
    if (dropGap === null || r < 0) return undefined;
    if (dropGap === r) return `inset 0 3px 0 ${PICK}`;
    if (dropGap === rows.length && r === rows.length - 1) return `inset 0 -3px 0 ${PICK}`;
    return undefined;
  };

  const box = range();
  const inRange = (r: number, c: number) =>
    !!box && !!sel?.to && r >= box.r1 && r <= box.r2 && c >= box.c1 && c <= box.c2;

  const cell = (r: number, c: number, value: string, head: boolean) => {
    const picked = sel?.r === r && sel?.c === c;
    const mark = value.trim();
    const isCovered = covered(r, c);
    const lone = !isCovered && isMergeMark(mark); // 합칠 칸이 없는 기호 (메일에서는 빈 칸)
    const bg = inRange(r, c) ? RANGE_BG : isCovered ? MERGED_BG : head ? HEAD_BG : isMarked(value) ? HL_COLOR : "#fff";
    const hint = isCovered ? (mark === UP ? TEXT.mergedUp : TEXT.mergedLeft) : lone ? TEXT.noTarget
      : !head && header[c] === "식품유형/품목명" ? TEXT.foodHint : "";
    return (
      <td key={c} style={{ border: `1px solid ${GRID}`, padding: 0, background: bg, outline: picked ? `2px solid ${PICK}` : "none", outlineOffset: -2, boxShadow: dropLine(r) }}>
        <input
          title={isCovered || lone ? hint : value}
          data-r={r}
          data-c={c}
          aria-label={head ? `${TEXT.headRow} ${colName(c)}` : `${rowNo(r)}행 ${colName(c)}열`}
          // 합친 칸은 비어 보이고 "↑ 위와 합침"이 흐리게 보인다. 글자를 치면 합침이 풀린다
          value={isCovered || lone ? "" : value}
          placeholder={hint}
          onMouseDown={(e) => {
            // Shift+클릭: 고른 칸부터 여기까지 여러 칸 고르기
            if (!e.shiftKey || !sel) return;
            e.preventDefault();
            setSel({ r: sel.r, c: sel.c, to: { r, c } });
          }}
          onFocus={() => setSel({ r, c })}
          onChange={(e) => setCell(r, c, e.target.value)}
          onKeyDown={(e) => onKeyDown(e, r, c)}
          onPaste={(e) => onPaste(e, r, c)}
          style={{
            width: "100%",
            boxSizing: "border-box",
            border: "none",
            outline: "none",
            background: "transparent",
            padding: "5px 6px",
            fontFamily: "inherit",
            fontSize: 13,
            fontWeight: head ? 700 : 400,
          }}
        />
      </td>
    );
  };

  const rowName = (r: number) => (r < 0 ? TEXT.headRow : isHeadRow(r) ? TEXT.headRowN(g(r) + 1) : `${rowNo(r)}행`);
  const picks = box && sel?.to ? (box.r2 - box.r1 + 1) * (box.c2 - box.c1 + 1) : 1;
  const selText = sel ? TEXT.selected(rowName(sel.r), colName(sel.c)) + (picks > 1 ? TEXT.range(picks) : "") : TEXT.noSelect;
  const rowPicked = !!sel && sel.r >= 0;

  return (
    <div style={{ margin: "8px 0" }}>
      {/* 여는 버튼은 글자가 바뀌지 않고, 열려 있는 동안 눌린 모양. 닫기는 창 오른쪽 위 [✕ 닫기] */}
      <button type="button" disabled={disabled} onClick={toggle} aria-pressed={open}
        style={open ? { background: BAND, borderColor: color.border, fontWeight: 700 } : undefined}>{TEXT.edit}</button>{" "}
      {/* 고르면 바로 커서 아래에 넣는다. 이 메일 종류에 맞는 표만 보인다 */}
      <select value="" disabled={disabled || presets.length === 0} aria-label={TEXT.insert}
        title={presets.length === 0 ? TEXT.noPresetTitle : undefined} onChange={(e) => insert(Number(e.target.value))}>
        <option value="" disabled>{presets.length === 0 ? TEXT.noPreset : TEXT.insert}</option>
        {presets.map((p, k) => <option key={`${p.label}-${k}`} value={k}>{p.label}</option>)}
      </select>
      {tools}
      <HelpTip />

      {open && (
        <div style={{ marginTop: 8, padding: 10, border: `1px solid ${color.border}`, borderRadius: 10, background: color.surface }}>
          {/* 창 머리: 왼쪽 표 고르기, 오른쪽 위 닫기 */}
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {tables.length === 0 ? (
              <p style={{ margin: 0, color: color.muted }}>{TEXT.noTable}</p>
            ) : (
              <select aria-label={TEXT.pick} value={idx} onChange={(e) => load(Number(e.target.value))}>
                {tables.map((t, k) => <option key={t.start} value={k}>{label(t, k)}</option>)}
              </select>
            )}
            <span style={{ flex: 1 }} />
            <button type="button" onClick={toggle} title={TEXT.closeTitle} aria-label={TEXT.closeTitle}>{TEXT.close}</button>
          </div>
          {tables.length > 0 && (
            <>

              {/* 엑셀 리본처럼: 고른 칸 기준으로 행·열을 넣고 지운다 */}
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center", margin: "8px 0", padding: "6px 8px", background: BAND, border: `1px solid ${GRID}`, borderRadius: 6 }}>
                {/* 묶음: 행·열 | 행 형광펜 | 합치기 | 머리줄 */}
                <span style={GROUP}>
                  <span style={GROUP_LABEL}>{TEXT.groupRows}</span>
                  <button type="button" onClick={addRow}>{TEXT.addRow}</button>
                  <button type="button" disabled={!rowPicked} onClick={delRow}>{TEXT.delRow}</button>
                  {!fixedCols && <button type="button" onClick={addCol}>{TEXT.addCol}</button>}
                  {!fixedCols && <button type="button" disabled={!sel || header.length <= 1} onClick={delCol}>{TEXT.delCol}</button>}
                </span>
                <span style={GROUP}>
                  <button type="button" disabled={!rowPicked} onClick={rowHighlight} title={TEXT.rowHighlightTitle}
                    style={{ background: "#fffbcc" }}>{TEXT.rowHighlight}</button>
                </span>
                {/* 칸 합치기 (과거 메일 2·8번처럼 분류·관련 화주 칸을 여러 행에 걸치기) */}
                <span style={GROUP}>
                  <span style={GROUP_LABEL}>{TEXT.groupMerge}</span>
                  <button type="button" disabled={!sel} onClick={mergeUp} title={TEXT.mergeUpTitle} style={SMALL}>{TEXT.mergeUp}</button>
                  <button type="button" disabled={!sel} onClick={mergeLeft} title={TEXT.mergeLeftTitle} style={SMALL}>{TEXT.mergeLeft}</button>
                  <button type="button" disabled={!sel} onClick={unmerge} title={TEXT.unmergeTitle} style={SMALL}>{TEXT.unmerge}</button>
                </span>
                <span style={{ ...GROUP, borderRight: "none" }}>
                  <button type="button" disabled={heads >= MAX_HEADS} onClick={addHead} title={TEXT.addHeadTitle} style={SMALL}>{TEXT.addHead}</button>
                </span>
                <span style={{ fontSize: 12, color: color.muted, marginLeft: 4 }}>{selText}</span>
                <span style={{ flex: 1 }} />
                <button type="button" onClick={apply} style={{ fontWeight: 700 }}>{TEXT.apply}</button>
              </div>

              <div ref={gridRef} style={{ overflowX: "auto" }}>
                <table style={{ borderCollapse: "collapse", tableLayout: "fixed", width: 56 + header.reduce((sum, _, c) => sum + colWidth(c), 0) }}>
                  <colgroup>
                    <col style={{ width: 56 }} />
                    {header.map((_, c) => <col key={c} style={{ width: colWidth(c) }} />)}
                  </colgroup>
                  <thead>
                    <tr>
                      <th style={{ ...BAND_CELL, width: 56 }} />
                      {header.map((_, c) => (
                        <th key={c} style={{ ...BAND_CELL, position: "relative", background: sel?.c === c ? "#dfe3e8" : BAND }}>
                          {colName(c)}
                          {/* 열 너비 손잡이: 끌어서 조절, 두 번 누르면 글 길이에 맞춤 */}
                          <span role="separator" aria-orientation="vertical" title={TEXT.resize}
                            onMouseDown={(e) => startResize(e, c)} onDoubleClick={() => autoFit(c)}
                            style={{ position: "absolute", top: 0, right: -4, width: 8, height: "100%", cursor: "col-resize", zIndex: 1 }} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <th style={{ ...BAND_CELL, background: HEAD_BG, fontWeight: 700, color: "#1a3d7c" }}>{TEXT.headRow}</th>
                      {header.map((h, c) => cell(-1, c, h, true))}
                    </tr>
                    {rows.map((row, r) => isHeadRow(r) ? (
                      // 둘째·셋째 머리줄: 끌어 옮기지 않는다
                      <tr key={r}>
                        <th style={{ ...BAND_CELL, background: HEAD_BG, fontWeight: 700, color: "#1a3d7c" }}>{TEXT.headRowN(g(r) + 1)}</th>
                        {row.map((v, c) => cell(r, c, v, true))}
                      </tr>
                    ) : (
                      <tr key={r} onDragOver={(e) => onDragOverRow(e, r)} onDrop={onDropRow}
                        style={{ opacity: dragFrom === r ? 0.45 : 1 }}>
                        <th draggable title={TEXT.drag}
                          onDragStart={(e) => { setDragFrom(r); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", String(r)); }}
                          onDragEnd={() => { setDragFrom(null); setDropGap(null); }}
                          style={{ ...BAND_CELL, cursor: "grab", boxShadow: dropLine(r), background: sel?.r === r ? "#dfe3e8" : BAND }}>⋮⋮ {rowNo(r)}</th>
                        {row.map((v, c) => cell(r, c, v, false))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {blanks && (
                // 엑셀 붙여넣기 뒤에만 보인다: 빈 칸이 있는 열을 골라 위 칸과 합친다 (진짜 빈 칸일 수 있어 자동으로 하지 않음)
                <p style={{ margin: "6px 0 0", padding: "6px 8px", fontSize: 13, background: color.primarySoft, borderRadius: 6 }}>
                  {TEXT.blankAsk}{" "}
                  {blanks.cols.map((j) => (
                    <button key={j} type="button" onClick={() => fillBlanks(j)} style={{ ...SMALL, marginRight: 4 }}>
                      {TEXT.blankCol(colName(j), header[j] ?? "")}
                    </button>
                  ))}
                  <button type="button" onClick={() => setBlanks(null)} style={SMALL}>{TEXT.blankNo}</button>
                </p>
              )}
              {note && (
                <p style={{ margin: "6px 0 0", fontSize: 13, color: note === TEXT.lost || note === TEXT.outOfSync ? color.danger : color.muted }}>
                  {note}
                  {note === TEXT.outOfSync && (
                    <> <button type="button" onClick={() => load(Math.min(idx, tables.length - 1), tables, false)}>{TEXT.reload}</button></>
                  )}
                </p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
