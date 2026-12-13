// 메일 모양에서 바로 고치기(3단계)의 표 동작: 행·열 넣기·지우기·옮기기, 칸 합치기·풀기, 형광펜, 엑셀 붙여넣기.
// 규칙: 합친 칸 ^ <, 머리줄과 본문은 합치지 않음, 덩어리 맨 위 행을 지우면 아래 행이 값을 물려받음.
// 12/10 KHW(4단계): 옛 [표 고치기] 창(TableEditor)을 지우고 표 고치기는 이 화면 하나로 모았다.
// 모든 함수는 글(grid)을 바꾸지 않고 새 글을 돌려준다.
// grid: 머리줄부터 모든 행 (grid[0] = 첫 머리줄, 서버 data-r 번호와 같음), heads: 머리줄 수.
import { type Deco, isMarked, markCell, unmarkCell } from "./highlight";
import { LEFT, UP, isMergeMark, mergeOwners, resolveMerges } from "./tableText";

export interface Grid { grid: string[][]; heads: number }
export interface Box { r1: number; r2: number; c1: number; c2: number }
export type OpResult = Grid | { error: string };

export const MAX_HEADS = 3;

const copy = (g: string[][]) => g.map((row) => [...row]);
const width = (g: string[][]) => Math.max(...g.map((r) => r.length));

/** 칸 하나 바꾸기 (칸 수가 모자라면 빈 칸으로 늘린다). */
export function setCell({ grid, heads }: Grid, r: number, c: number, v: string): Grid {
  const G = copy(grid);
  while (G[r].length <= c) G[r].push("");
  G[r][c] = v;
  return { grid: G, heads };
}

/** r행 바로 아래에 빈 행. 머리줄을 골랐으면 본문 첫 행 자리에 넣는다. */
export function addRowBelow({ grid, heads }: Grid, r: number): Grid & { at: number } {
  const at = Math.max(heads, r + 1);
  const G = copy(grid);
  G.splice(at, 0, Array<string>(width(grid)).fill(""));
  return { grid: G, heads, at };
}

/** r행 지우기. 첫 머리줄은 못 지운다. 합친 덩어리의 맨 위 행을 지우면 바로 아래 행이 값을 물려받는다. */
export function deleteRow({ grid, heads }: Grid, r: number): OpResult {
  if (r === 0) return { error: "열 이름 첫 줄은 지울 수 없어요." };
  if (r >= heads && grid.length - heads <= 1) return { error: "표에 본문 행이 하나뿐이라 지울 수 없어요. 표를 통째로 빼려면 [글] 보기에서 지워 주세요." };
  const G = copy(grid);
  const res = resolveMerges(grid, heads);
  if (r + 1 < G.length) G[r + 1] = G[r + 1].map((v, j) => (v.trim() === UP && (G[r][j] ?? "").trim() !== UP ? res[r + 1][j] : v));
  G.splice(r, 1);
  return { grid: G, heads: r < heads ? heads - 1 : heads };
}

/** c열 바로 오른쪽에 새 열. */
export function addColRight({ grid, heads }: Grid, c: number, name: string): Grid & { at: number } {
  const at = c + 1;
  const G = grid.map((row, i) => [...row.slice(0, at), i === 0 ? name : "", ...row.slice(at)]);
  return { grid: G, heads, at };
}

/** c열 지우기. 합친 칸은 먼저 풀어 값을 채운 뒤 지운다 (옆으로 합친 칸이 어긋나지 않게). */
export function deleteCol({ grid, heads }: Grid, c: number): OpResult {
  if (width(grid) <= 1) return { error: "열이 하나뿐이라 지울 수 없어요." };
  const res = resolveMerges(grid, heads);
  const G = grid.map((row, i) => row.map((v, j) => (v.trim() === LEFT && j === c + 1 ? res[i][j] : v)).filter((_, j) => j !== c));
  return { grid: G, heads };
}

/** 머리줄 아래에 빈 머리줄 한 줄 (최대 MAX_HEADS줄). */
export function addHeadRow({ grid, heads }: Grid): OpResult {
  if (heads >= MAX_HEADS) return { error: `머리줄은 ${MAX_HEADS}줄까지 만들 수 있어요.` };
  const G = copy(grid);
  G.splice(heads, 0, Array<string>(width(grid)).fill(""));
  return { grid: G, heads: heads + 1 };
}

/** 고른 칸(여러 행이면 맨 위 칸은 남기고)을 위 칸과 합친다. */
export function mergeUp({ grid, heads }: Grid, b: Box): OpResult {
  const top = b.r1 === b.r2 ? b.r1 : b.r1 + 1;
  if (top === 0 || top === heads || (b.r1 < heads && b.r2 >= heads)) {
    return { error: "맨 위 행·본문 첫 행은 위와 합칠 수 없어요 (머리줄과 본문은 합치지 않아요)." };
  }
  const G = copy(grid);
  for (let r = top; r <= b.r2; r += 1) for (let c = b.c1; c <= b.c2; c += 1) G[r][c] = UP;
  return { grid: G, heads };
}

/** 고른 칸(여러 열이면 맨 왼쪽 칸은 남기고)을 왼쪽 칸과 합친다. */
export function mergeLeft({ grid, heads }: Grid, b: Box): OpResult {
  const left = b.c1 === b.c2 ? b.c1 : b.c1 + 1;
  if (left === 0) return { error: "맨 왼쪽 열은 왼쪽과 합칠 수 없어요." };
  const G = copy(grid);
  for (let r = b.r1; r <= b.r2; r += 1) for (let c = left; c <= b.c2; c += 1) G[r][c] = LEFT;
  return { grid: G, heads };
}

/** 고른 칸이 들어 있는 합친 칸을 모두 푼다: 주인 칸만 남기고 합쳐졌던 칸은 빈 칸. */
export function unmerge({ grid, heads }: Grid, b: Box): Grid {
  const owners = mergeOwners(grid, heads);
  const picked = new Set<string>();
  for (let r = b.r1; r <= b.r2; r += 1) for (let c = b.c1; c <= b.c2; c += 1) picked.add(String(owners[r]?.[c]));
  const G = grid.map((row, i) => row.map((v, j) => (isMergeMark(v) && picked.has(String(owners[i][j])) ? "" : v)));
  return { grid: G, heads };
}

/** 고른 칸들 꾸미기(기본 형광펜): 모두 꾸며져 있으면 지우고, 아니면 모두 꾸민다. 합친 칸 기호·빈 칸은 건너뛴다. */
export function highlightCells({ grid, heads }: Grid, b: Box, m: Deco = "=="): Grid {
  const cells: [number, number][] = [];
  for (let r = b.r1; r <= b.r2; r += 1) for (let c = b.c1; c <= b.c2; c += 1) {
    const v = grid[r]?.[c] ?? "";
    if (!isMergeMark(v) && (m === "==" || v.trim())) cells.push([r, c]);
  }
  const on = !cells.every(([r, c]) => isMarked(grid[r][c] ?? "", m));
  const G = copy(grid);
  for (const [r, c] of cells) G[r][c] = on ? markCell(G[r][c] ?? "", m) : unmarkCell(G[r][c] ?? "", m);
  return { grid: G, heads };
}

/** r행 전체 형광펜 (과거 메일: 같은 제조사 행 등). 본문 행만. */
export function highlightRow(g: Grid, r: number): OpResult {
  if (r < g.heads) return { error: "행 형광펜은 본문 행에만 칠할 수 있어요. 머리줄 칸은 [칸 형광펜]을 써 주세요." };
  return highlightCells(g, { r1: r, r2: r, c1: 0, c2: width(g.grid) - 1 });
}

/**
 * 엑셀에서 복사한 칸을 (r, c)부터 오른쪽·아래로 채운다. 모자라는 행은 늘린다.
 * 열은 fixedCols면(부적합 표) 넘치는 칸을 버리고, 아니면 새 열을 만든다.
 */
export function pasteBlock({ grid, heads }: Grid, r: number, c: number, block: string[][], fixedCols: boolean, newCol: (n: number) => string): Grid {
  const G = copy(grid);
  const need = c + Math.max(...block.map((b) => b.length));
  let n = width(G);
  while (!fixedCols && n < need) {
    G.forEach((row, i) => row.push(i === 0 ? newCol(n + 1) : ""));
    n += 1;
  }
  const start = Math.max(r, heads); // 머리줄에 붙이면 본문 첫 행부터 채운다 (열 이름이 지워지지 않게)
  block.forEach((vals, i) => {
    while (G.length <= start + i) G.push(Array<string>(n).fill(""));
    vals.forEach((v, j) => {
      if (c + j < n) G[start + i][c + j] = v;
    });
  });
  return { grid: G, heads };
}

/**
 * 본문 행 r을 한 칸 위(-1)·아래(+1)로 옮긴다. 머리줄은 옮기지 않는다 (옛 [표 고치기]의 행 끌어 옮기기, 12/10).
 * 합친 칸이 몰래 다른 행과 붙지 않게: 옮긴 행·빠진 자리 아래 행·들어간 자리 아래 행의 "^"는 값으로 바꾼다.
 */
export function moveRow({ grid, heads }: Grid, r: number, dir: -1 | 1): OpResult & { at?: number } {
  const dest = r + dir;
  if (r < heads) return { error: "열 이름 줄은 옮길 수 없어요." };
  if (dest < heads || dest >= grid.length) return { error: dir < 0 ? "맨 위 행이에요." : "맨 아래 행이에요." };
  const res = resolveMerges(grid, heads);
  const fill = (i: number, only?: (j: number) => boolean) =>
    grid[i].map((v, j) => (v.trim() === UP && (!only || only(j)) ? res[i][j] : v));
  const items = grid.map((row, i) => ({ row, i }));
  // 빠진 자리 아래 행: 옮긴 행이 덩어리 맨 위였던 칸만 값을 물려받는다
  if (r + 1 < grid.length) items[r + 1] = { row: fill(r + 1, (j) => (grid[r][j] ?? "").trim() !== UP), i: r + 1 };
  const [moved] = items.splice(r, 1);
  items.splice(dest, 0, { row: fill(moved.i), i: moved.i });
  // 들어간 자리 아래 행의 "^"가 옮긴 행과 합쳐지지 않게
  if (dest + 1 < items.length) items[dest + 1] = { row: fill(items[dest + 1].i), i: items[dest + 1].i };
  return { grid: items.map((x) => [...x.row]), heads, at: dest };
}

/** 엑셀에서 붙인 행(from~to) 중 빈 칸이 있는 열 (c1~c2). 엑셀의 합친 칸은 맨 위 칸에만 글자가 오고 나머지는 빈 칸으로 붙는다. */
export function blankCols({ grid, heads }: Grid, from: number, to: number, c1: number, c2: number): number[] {
  const out: number[] = [];
  for (let j = c1; j <= c2; j += 1) {
    if (grid.some((row, i) => i > Math.max(from, heads) && i <= to && (row[j] ?? "").trim() === "")) out.push(j);
  }
  return out;
}

/** 붙인 행(from~to)에서 col 열의 빈 칸을 모두 위 칸과 합친다 ("^"). 바꾼 칸 수도 돌려준다. */
export function fillBlanksUp({ grid, heads }: Grid, from: number, to: number, col: number): Grid & { n: number } {
  let n = 0;
  const G = grid.map((row, i) => row.map((v, j) => {
    if (j !== col || i <= Math.max(from, heads) || i > to || v.trim() !== "") return v;
    n += 1;
    return UP;
  }));
  return { grid: G, heads, n };
}
