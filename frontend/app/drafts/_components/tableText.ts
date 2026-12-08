// B2-04 메일 본문 글 속 표(`| 칸 | 칸 |` 줄) ↔ 칸 목록 바꾸기 (KHW).
// 담당자가 세로줄(|)을 직접 세지 않고 표를 고칠 수 있게, [표 고치기] 창과 엑셀 붙여넣기가 쓴다.
// 표 모양 규칙은 서버(report/section1_unfit.py → send/mail_html.py)와 같다:
//   첫 줄 = 머리줄, 둘째 줄 = |---|---| 구분줄, 나머지 = 한 건 한 줄.
//   칸 합치기(12/4 KHW, 과거 메일 2·8번): 칸에 "^"만 = 위 칸과, "<"만 = 왼쪽 칸과 합침.
//   구분줄 위는 모두 머리줄(머리줄 2줄 가능). 칸 안 줄바꿈은 " // ".
import type { MailKind } from "../../../lib/types/core";

export interface TableBlock {
  start: number; // 본문에서 표가 시작하는 줄 번호 (0부터)
  end: number; // 표가 끝난 다음 줄 번호
  indent: string; // 표 줄 앞 칸 띄우기 (본문 모양 유지)
  header: string[]; // 첫 머리줄
  rows: string[][]; // 나머지 줄 (앞 heads-1 줄은 둘째·셋째 머리줄)
  heads: number; // 머리줄 수 (1 이상)
  section: string | null; // 표가 들어 있는 섹션 제목 (예: "1. 수입식품 부적합 내역")
}


// [새 표 넣기]에서 고르는 머리줄 (서버 config/b2/report.json과 같은 칸).
// 담당자용 메일에는 담당자용 표만, 고객사 메일에는 고객사용 표만 보인다 (고객사 메일에는 관련 화주 열이 없음).
// 출처 칸은 없다: 제조/수출회사 글자에 "[회사](주소)"로 원문 링크를 건다 (12/8 미팅, 서버와 같음).
const UNFIT_STAFF = ["제조국가", "제조/수출회사", "식품유형/품목명", "위반 내역 (부적합 사유)", "관련 화주"];
const UNFIT_CUSTOMER = ["제조국가", "제조/수출회사", "식품유형/품목명", "위반 내역 (부적합 사유)"];
const INSPECTION = ["원산지", "대상식품", "검사항목"];
// section: 본문에 커서를 두지 않았을 때 넣을 섹션 (제목에 이 글자가 든 섹션 끝)
// subHeads: 둘째 머리줄부터 (칸 합치기 ^ < 포함). 과거 메일 2번 "검사 대상"이 "분류 | 품목명" 위에 걸친 모양 (12/4 KHW)
export const TABLE_PRESETS: { label: string; header: string[]; subHeads?: string[][]; kinds: MailKind[]; section?: string }[] = [
  { label: "부적합 표", header: UNFIT_STAFF, kinds: ["staff_summary"], section: "부적합" },
  { label: "부적합 표", header: UNFIT_CUSTOMER, kinds: ["customer"], section: "부적합" },
  { label: "검사지시 대상 표", header: INSPECTION, kinds: ["staff_summary", "customer"], section: "검사지시" },
  {
    label: "검사지시 표 (분류별)",
    header: ["검사 대상", "<", "검사 항목", "관련 화주"],
    subHeads: [["분류", "품목명", "^", "^"]],
    kinds: ["staff_summary"],
    section: "검사지시",
  },
  {
    label: "검사지시 표 (분류별)",
    header: ["검사 대상", "<", "검사 항목"], // 고객사 메일에는 관련 화주 칸이 없다
    subHeads: [["분류", "품목명", "^"]],
    kinds: ["customer"],
    section: "검사지시",
  },
  // 빈 표는 열 수만 골라 넣고 [+ 열]·[+ 머리줄]로 맞춘다 (12/9 KHW: 고정 표는 부적합·검사지시만)
  { label: "빈 표 (2열)", header: ["열 1", "열 2"], kinds: ["staff_summary", "customer"] },
  { label: "빈 표 (3열)", header: ["열 1", "열 2", "열 3"], kinds: ["staff_summary", "customer"] },
  { label: "빈 표 (4열)", header: ["열 1", "열 2", "열 3", "열 4"], kinds: ["staff_summary", "customer"] },
];

// 부적합 표는 과거 메일에서 칸이 늘 같아 열을 넣거나 지우지 않는다 (12/3 KHW). 검사지시·빈 표는 메일마다 칸이 달라 그대로 둔다.
export const isUnfitTable = (header: string[]) => header.some((h) => cleanCell(h) === UNFIT_STAFF[3]);

export const presetsFor = (kind: MailKind) => TABLE_PRESETS.filter((p) => p.kinds.includes(kind));

// "1. 수입식품 부적합 내역" 같은 섹션 제목 줄. 제목은 들여쓰지 않으므로 줄 맨 앞부터 본다
// (재안내 글의 들여쓴 "1. 대상 제품:" 같은 줄을 섹션 제목으로 읽지 않게, 12/4)
const SECTION = /^\d+\.\s/;

/** start 줄 위로 올라가며 가장 가까운 섹션 제목. */
function sectionAbove(lines: string[], start: number): string | null {
  for (let k = start - 1; k >= 0; k -= 1) {
    const t = lines[k].trim();
    if (SECTION.test(lines[k])) return t.replace(/\s*\(.*\)\s*$/, ""); // 뒤 "(부적합일자 : …)"는 뺀다
  }
  return null;
}

const SEP = /^\|(\s*:?-+:?\s*\|)+$/;

const isTableLine = (line: string) => line.trimStart().startsWith("|");

// 서버 mail_html._cells와 같게: 앞뒤 세로줄은 몇 개든 모두 뗀다 ("|| a | b |"도 2칸)
function splitCells(line: string): string[] {
  const s = line.trim().replace(/^\|+/, "").replace(/\|+$/, "");
  return s.split("|").map((c) => c.trim());
}

/** 칸 안 줄바꿈 표시 (메일에서 줄이 바뀐다). */
export const CELL_BR = " // ";

/** 칸 글 정리: 칸 안 줄바꿈은 " // "로, 연속 띄어쓰기는 한 칸으로, '|'는 '/'로 (표가 깨지지 않게). */
export function cleanCell(text: string): string {
  return text
    .replace(/\|/g, "/")
    .split(/\r?\n/)
    .map((part) => part.split(/\s+/).filter(Boolean).join(" "))
    .filter(Boolean)
    .join(CELL_BR);
}

// ---- 칸 합치기 (서버 send/mail_html.py의 _merge와 같은 규칙) ----
export const UP = "^"; // 위 칸과 합치기
export const LEFT = "<"; // 왼쪽 칸과 합치기
export const isMergeMark = (c: string) => c.trim() === UP || c.trim() === LEFT;

export type Pos = [number, number];

/**
 * 칸마다 주인 칸(합친 덩어리의 맨 위·맨 왼쪽) 위치. grid는 머리줄부터 모든 줄, heads는 머리줄 수.
 * 머리줄과 본문 첫 줄 사이는 합치지 않는다. 합칠 칸이 없는 기호 칸은 스스로 주인(= 빈 칸으로 보임).
 */
export function mergeOwners(grid: string[][], heads: number): Pos[][] {
  const owner: Pos[][] = [];
  grid.forEach((row, i) => {
    owner.push([]);
    row.forEach((raw, j) => {
      const c = raw.trim();
      let o: Pos | null = null;
      // 합친 칸이 늘 네모가 되게 (서버 mail_html._merge와 같은 규칙):
      //  ^ 는 위 칸이 옆으로 합친 칸이 아닐 때만, < 는 왼쪽 칸이 위아래로 합친 칸이 아닐 때만 합친다
      if (c === UP && i > 0 && i !== heads && j < owner[i - 1].length) {
        const up = owner[i - 1][j];
        const right = owner[i - 1][j + 1];
        const wide = !!right && right[0] === up[0] && right[1] === up[1];
        if (up[1] === j && !wide) o = up;
      } else if (c === LEFT && j > 0) {
        const left = owner[i][j - 1];
        if (left[0] === i) o = left;
      }
      owner[i].push(o ?? [i, j]);
    });
  });
  return owner;
}

/** 합친 칸 기호를 주인 칸 글자로 바꾼 표 (합침 풀기·행 옮기기에 쓴다). */
export function resolveMerges(grid: string[][], heads: number): string[][] {
  const owner = mergeOwners(grid, heads);
  return grid.map((row, i) => row.map((c, j) => {
    const [oi, oj] = owner[i][j];
    if (oi === i && oj === j) return isMergeMark(c) ? "" : c;
    return grid[oi][oj];
  }));
}

/** 본문에 있는 표 목록. */
export function findTables(body: string): TableBlock[] {
  const lines = body.split("\n");
  const out: TableBlock[] = [];
  let i = 0;
  while (i < lines.length) {
    if (!isTableLine(lines[i])) {
      i += 1;
      continue;
    }
    const start = i;
    while (i < lines.length && isTableLine(lines[i])) i += 1;
    const raw = lines.slice(start, i);
    const isSep = isSepLine;
    const block = raw.filter((l) => !isSep(l));
    if (block.length === 0) continue;
    const sep = raw.findIndex(isSep);
    const heads = sep > 0 ? Math.min(sep, block.length) : 1; // 구분줄 위는 모두 머리줄
    const header = splitCells(block[0]);
    const indent = lines[start].slice(0, lines[start].length - lines[start].trimStart().length);
    out.push({ start, end: i, indent, header, rows: block.slice(1).map(splitCells), heads, section: sectionAbove(lines, start) });
  }
  return out;
}

const isSepLine = (l: string) => SEP.test(l.trim().replace(/ /g, ""));

/** 표의 r번째 줄(구분줄 빼고 센 번호, 서버 data-r과 같음)이 본문 몇째 줄인지. */
export function rowLine(body: string, t: Pick<TableBlock, "start" | "end">, r: number): number | null {
  const lines = body.split("\n");
  let k = -1;
  for (let i = t.start; i < t.end; i += 1) {
    if (isSepLine(lines[i])) continue;
    k += 1;
    if (k === r) return i;
  }
  return null;
}

/**
 * 표 칸 하나만 바꾼 본문. 그 행의 줄만 다시 쓰고 다른 줄·칸은 손대지 않는다
 * (표 전체를 다시 쓰면 머리줄보다 긴 행의 칸이 잘리거나 짧은 행에 빈 칸이 생긴다, 12/8 리뷰).
 */
export function setCellText(body: string, t: TableBlock, r: number, c: number, value: string): string {
  const at = rowLine(body, t, r);
  if (at === null) return body;
  const lines = body.split("\n");
  const cells = splitCells(lines[at]);
  while (cells.length <= c) cells.push("");
  cells[c] = cleanCell(value);
  lines[at] = `${t.indent}| ${cells.join(" | ")} |`;
  return lines.join("\n");
}

/** 표 → 본문 줄들. 칸 수가 모자라는 줄은 빈 칸으로 채우고, 넘치는 칸은 버린다. */
export function tableToLines(t: Pick<TableBlock, "indent" | "header" | "rows"> & { heads?: number }): string[] {
  const n = t.header.length;
  const fit = (r: string[]) => Array.from({ length: n }, (_, k) => cleanCell(r[k] ?? ""));
  const line = (cells: string[]) => `${t.indent}| ${cells.join(" | ")} |`;
  const sub = Math.max(0, Math.min((t.heads ?? 1) - 1, t.rows.length)); // 둘째 머리줄부터
  return [
    line(fit(t.header)),
    ...t.rows.slice(0, sub).map((r) => line(fit(r))),
    `${t.indent}|${"---|".repeat(n)}`,
    ...t.rows.slice(sub).map((r) => line(fit(r))),
  ];
}

/** 본문의 표 하나를 새 내용으로 바꾼다. */
export function replaceTable(body: string, old: TableBlock, next: Pick<TableBlock, "header" | "rows"> & { heads?: number }): string {
  const lines = body.split("\n");
  lines.splice(old.start, old.end - old.start, ...tableToLines({ indent: old.indent, heads: old.heads, ...next }));
  return lines.join("\n");
}

/** 글자 위치(커서)가 있는 줄 번호. */
export function lineAt(body: string, pos: number): number {
  return body.slice(0, Math.max(0, pos)).split("\n").length - 1;
}

/** 제목에 word가 든 섹션의 마지막 글 줄이 시작하는 글자 위치. 그런 섹션이 없으면 null. */
export function sectionEndPos(body: string, word: string): number | null {
  const lines = body.split("\n");
  const k = lines.findIndex((l) => SECTION.test(l) && l.includes(word));
  if (k < 0) return null;
  let next = lines.findIndex((l, j) => j > k && SECTION.test(l));
  if (next < 0) next = lines.length;
  let last = next - 1;
  // 끝의 빈 줄과 "* 검사기간 내에…" 같은 고정 끝 문장 위에 넣는다
  while (last > k && (lines[last].trim() === "" || lines[last].trim().startsWith("*"))) last -= 1;
  return lines.slice(0, last).reduce((n, l) => n + l.length + 1, 0);
}

/** pos가 들어 있는 섹션의 제목 줄 (섹션 밖이면 null). */
export function sectionAt(body: string, pos: number): string | null {
  return sectionAbove(body.split("\n"), lineAt(body, pos) + 1);
}

/** 커서가 들어 있는 줄 다음에 새 표를 넣는다. 결과: [새 본문, 새 표가 시작하는 줄]. */
export function insertTableAt(body: string, pos: number, header: string[], rows: string[][], heads = 1): [string, number] {
  const lines = body.split("\n");
  let at = lineAt(body, pos) + 1;
  // 표 한가운데에 넣지 않도록 표 끝까지 내려간다
  while (at < lines.length && isTableLine(lines[at])) at += 1;
  const block = tableToLines({ indent: "   ", header, rows, heads });
  // 바로 위·아래가 다른 표면 빈 줄을 끼워 두 표가 하나로 붙지 않게 한다
  const before = at > 0 && isTableLine(lines[at - 1]) ? [""] : [];
  // 아래가 글이거나 다른 표거나 본문 끝이면 빈 줄을 한 줄 둔다 (12/9 KHW: 다음 섹션과 딱 붙어 그 사이에 줄을 넣을 수 없었음)
  const after = at >= lines.length || lines[at].trim() !== "" ? [""] : [];
  lines.splice(at, 0, ...before, ...block, ...after);
  return [lines.join("\n"), at + before.length];
}

const KNOWN_NAMES = [...UNFIT_STAFF, ...INSPECTION];
const squash = (s: string) => s.replace(/\s|\(.*?\)/g, "");

/** 이 행이 열 이름(머리행)처럼 보이는지: 절반 넘는 칸이 아는 열 이름(또는 표 머리행)과 비슷하면 그렇다. */
export function looksLikeHeader(row: string[], names: string[] = KNOWN_NAMES): boolean {
  const pool = names.map(squash).filter(Boolean);
  const hits = row.filter((c) => {
    const s = squash(c);
    return s !== "" && pool.some((n) => n.startsWith(s) || s.startsWith(n));
  }).length;
  return hits * 2 > row.length;
}

/**
 * 표 밖에 붙여 넣은 엑셀 칸 → 머리행 + 값 행.
 * - 첫 행이 열 이름처럼 보이면 그 행을 머리행으로 쓴다.
 * - 아니면 열 수가 같은 부적합 표 열 이름을 붙이고, 그것도 없으면 "열 1, 열 2…"를 붙인다.
 */
export function headerForPaste(rows: string[][]): { header: string[]; data: string[][]; guess: string | null } {
  if (looksLikeHeader(rows[0])) return { header: rows[0], data: rows.slice(1), guess: null };
  const n = Math.max(...rows.map((r) => r.length));
  const unfit = [UNFIT_STAFF, UNFIT_CUSTOMER].find((h) => h.length === n);
  if (unfit) return { header: unfit, data: rows, guess: "부적합 표" };
  return { header: Array.from({ length: n }, (_, k) => `열 ${k + 1}`), data: rows, guess: "열 1, 열 2…" };
}

/**
 * 엑셀에서 복사한 글(칸은 탭, 줄은 줄바꿈) → 칸 목록. 탭이 없으면 null(일반 글 붙여넣기).
 * 엑셀은 칸 안에 줄바꿈이 있으면 "따옴표"로 감싸 준다 → 따옴표 안 줄바꿈은 같은 칸으로 본다.
 */
export function parseTsv(text: string): string[][] | null {
  if (!text.includes("\t")) return null;
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  const src = text.replace(/\r\n?/g, "\n");
  for (let k = 0; k < src.length; k += 1) {
    const ch = src[k];
    if (quoted) {
      if (ch === '"' && src[k + 1] === '"') {
        cell += '"';
        k += 1;
      } else if (ch === '"') {
        quoted = false;
      } else {
        cell += ch;
      }
    } else if (ch === '"' && cell === "") {
      quoted = true;
    } else if (ch === "\t") {
      row.push(cell);
      cell = "";
    } else if (ch === "\n") {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += ch;
    }
  }
  if (cell !== "" || row.length > 0) {
    row.push(cell);
    rows.push(row);
  }
  const cleaned = rows.map((r) => r.map(cleanCell)).filter((r) => r.some((c) => c !== ""));
  return cleaned.length > 0 ? cleaned : null;
}
