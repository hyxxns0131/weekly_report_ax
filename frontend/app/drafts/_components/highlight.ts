// 본문 글 꾸밈 (12/3 KHW): 형광펜 "==글자==", 굵게 "**글자**"(Ctrl+B), 밑줄 "__글자__"(Ctrl+U).
// 표 칸 전체는 "| ==칸== |"처럼 칸마다 적는다.
// 메일(HTML)에서 노란 바탕·굵게·밑줄로 바꾸는 일은 서버 send/mail_html.py 한 곳에서 한다.

export const HL_COLOR = "#ffff00";

export type Deco = "==" | "**" | "__";

const esc = (m: Deco) => m.replace(/\*/g, "\\*");
const whole = (m: Deco) => new RegExp(`^${esc(m)}([\\s\\S]*)${esc(m)}$`);

/** 칸(또는 글) 전체가 이 꾸밈인지. 기본은 형광펜. */
export const isMarked = (text: string, m: Deco = "==") => whole(m).test(text.trim());
// 감쌀 때 안쪽에 이미 있던 같은 꾸밈은 먼저 푼다: "==가 ==나== 다==" 처럼 겹치면 ==끼리 엉뚱하게 짝지어져 꾸밈이 깨진다 (12/8 KHW)
const pairs = (m: Deco) => new RegExp(`${esc(m)}(.+?)${esc(m)}`, "g");
const stripDeco = (text: string, m: Deco) => text.replace(pairs(m), "$1");
export const markCell = (text: string, m: Deco = "==") => (isMarked(text, m) ? text.trim() : `${m}${stripDeco(text.trim(), m)}${m}`);
export const unmarkCell = (text: string, m: Deco = "==") => text.trim().replace(whole(m), "$1").trim();

const isTableLine = (line: string) => line.trimStart().startsWith("|");
const isSepLine = (line: string) => /^\|(\s*:?-+:?\s*\|)+$/.test(line.trim().replace(/\s/g, ""));
const cellsOf = (line: string) => line.trim().replace(/^\||\|$/g, "").split("|");
// 합친 칸 기호 "^"(위와)·"<"(왼쪽과)는 꾸미지 않는다 (==^==가 되면 합침이 깨진다, 12/4)
const isMergeMark = (c: string) => c.trim() === "^" || c.trim() === "<";

/** 표 한 줄의 모든 칸을 꾸미거나(on) 지운다. 구분 줄은 그대로. 빈 칸은 형광펜만 칠한다. */
function tableRow(line: string, on: boolean, m: Deco): string {
  if (isSepLine(line)) return line;
  const indent = line.slice(0, line.length - line.trimStart().length);
  const next = cellsOf(line).map((c) => {
    if (isMergeMark(c)) return c.trim();
    if (!on) return unmarkCell(c, m);
    return !c.trim() && m !== "==" ? c.trim() : markCell(c, m);
  });
  return `${indent}| ${next.join(" | ")} |`;
}

/** 글 한 줄 전체(앞 칸 띄우기는 두고)를 꾸미거나 지운다. */
function textLine(line: string, on: boolean, m: Deco): string {
  const body = line.trimStart();
  if (!body) return line;
  const indent = line.slice(0, line.length - body.length);
  return indent + (on ? markCell(body, m) : unmarkCell(body, m));
}

/**
 * 한 칸(또는 표가 아닌 한 줄) 안 글자 [from, to)를 꾸미거나 푼다. 글자마다 "꾸밈 있음"을 표시해 두고 다시 감싸서,
 * 안에 꾸민 낱말이 있어도 겹치지 않는다. 고른 글자가 모두 꾸며져 있으면 풀고, 하나라도 아니면 모두 꾸민다.
 * 결과: [새 글, 새 고른 시작, 새 고른 끝] (seg 기준 자리).
 */
function toggleSpan(seg: string, from: number, to: number, m: Deco): [string, number, number] {
  const chars: string[] = [];
  const on: boolean[] = [];
  const at: number[] = []; // seg 자리 → 글자 번호
  const re = pairs(m);
  let last = 0;
  const push = (text: string, flag: boolean, base: number) => {
    for (let i = 0; i < text.length; i += 1) {
      at[base + i] = chars.length;
      chars.push(text[i]);
      on.push(flag);
    }
  };
  for (const mt of seg.matchAll(re)) {
    const i = mt.index ?? 0;
    push(seg.slice(last, i), false, last);
    for (let j = 0; j < m.length; j += 1) at[i + j] = chars.length; // 여는 표시
    push(mt[1], true, i + m.length);
    const close = i + m.length + mt[1].length;
    for (let j = 0; j < m.length; j += 1) at[close + j] = chars.length; // 닫는 표시
    last = i + mt[0].length;
  }
  push(seg.slice(last), false, last);
  at[seg.length] = chars.length;
  const a = at[from];
  const b = at[to];
  const turnOn = !on.slice(a, b).every(Boolean);
  for (let k = a; k < b; k += 1) on[k] = turnOn;
  // 다시 감싸기 (꾸민 글자가 이어지는 덩어리마다 한 번). pos: 글자 번호 → 새 글 자리
  let out = "";
  const pos: number[] = [];
  for (let i = 0; i < chars.length; i += 1) {
    if (on[i] && (i === 0 || !on[i - 1])) out += m;
    pos[i] = out.length;
    out += chars[i];
    if (on[i] && (i === chars.length - 1 || !on[i + 1])) out += m;
  }
  // 새로 고른 곳: 고른 글자 + 바로 붙은 꾸밈 표시
  let s0 = a < chars.length ? pos[a] : out.length;
  let s1 = b > 0 ? pos[b - 1] + 1 : 0;
  if (out.slice(s0 - m.length, s0) === m) s0 -= m.length;
  if (out.slice(s1, s1 + m.length) === m) s1 += m.length;
  return [out, s0, Math.max(s0, s1)];
}

/**
 * 고른 글자 [start, end)를 꾸미거나(m: == 형광펜, ** 굵게, __ 밑줄), 이미 꾸며져 있으면 지운다.
 * - 한 줄 안 일부: 그 글자만 감싼다
 * - 여러 줄이나 표 줄: 줄마다 (표는 칸마다) 감싼다 → 표 행 전체
 * 결과: [새 본문, 새 고른 시작, 새 고른 끝]. 고른 글자가 없으면 null.
 */
export function toggleDeco(body: string, start: number, end: number, m: Deco = "=="): [string, number, number] | null {
  if (start >= end) return null;
  const picked = body.slice(start, end);

  // 한 줄 안 일부 (표 칸 경계 "|"가 없을 때): 그 칸(표가 아니면 그 줄) 안에서 글자 단위로
  if (!picked.includes("\n") && !picked.includes("|")) {
    const line = body.slice(body.lastIndexOf("\n", start - 1) + 1, end);
    if (!isTableLine(line) || picked.trim()) {
      const lineEnd = body.indexOf("\n", end) < 0 ? body.length : body.indexOf("\n", end);
      const segStart = Math.max(body.lastIndexOf("\n", start - 1), body.lastIndexOf("|", start - 1)) + 1;
      const pipe = body.indexOf("|", end);
      const segEnd = pipe >= 0 && pipe < lineEnd ? pipe : lineEnd;
      const [seg, s0, s1] = toggleSpan(body.slice(segStart, segEnd), start - segStart, end - segStart, m);
      return [body.slice(0, segStart) + seg + body.slice(segEnd), segStart + s0, segStart + s1];
    }
  }

  // 여러 줄 (또는 표 칸을 넘는 고르기): 고른 줄 전체를 줄 단위로
  const from = body.lastIndexOf("\n", start - 1) + 1;
  let to = body.indexOf("\n", end - (body[end - 1] === "\n" ? 1 : 0));
  if (to < 0) to = body.length;
  const lines = body.slice(from, to).split("\n");
  const content = lines.filter((l) => l.trim() && !isSepLine(l));
  // 모두 꾸며져 있으면 지우고, 하나라도 아니면 모두 꾸민다
  const allOn = content.length > 0 && content.every((l) =>
    isTableLine(l) ? cellsOf(l).every((c) => isMergeMark(c) || isMarked(c, m) || (m !== "==" && !c.trim())) : isMarked(l, m));
  const next = lines.map((l) => (isTableLine(l) ? tableRow(l, !allOn, m) : textLine(l, !allOn, m))).join("\n");
  return [body.slice(0, from) + next + body.slice(to), from, from + next.length];
}

/** 형광펜 (예전 이름). */
export const toggleHighlight = (body: string, start: number, end: number) => toggleDeco(body, start, end, "==");
