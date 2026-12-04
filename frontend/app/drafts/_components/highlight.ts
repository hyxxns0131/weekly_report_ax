// 본문 글 꾸밈 (12/3 KHW): 형광펜 "==글자==", 굵게 "**글자**"(Ctrl+B), 밑줄 "__글자__"(Ctrl+U).
// 표 칸 전체는 "| ==칸== |"처럼 칸마다 적는다.
// 메일(HTML)에서 노란 바탕·굵게·밑줄로 바꾸는 일은 서버 send/mail_html.py 한 곳에서 한다.

export const HL_COLOR = "#ffff00";

export type Deco = "==" | "**" | "__";

const esc = (m: Deco) => m.replace(/\*/g, "\\*");
const whole = (m: Deco) => new RegExp(`^${esc(m)}([\\s\\S]*)${esc(m)}$`);

/** 칸(또는 글) 전체가 이 꾸밈인지. 기본은 형광펜. */
export const isMarked = (text: string, m: Deco = "==") => whole(m).test(text.trim());
export const markCell = (text: string, m: Deco = "==") => (isMarked(text, m) ? text.trim() : `${m}${text.trim()}${m}`);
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
 * 고른 글자 [start, end)를 꾸미거나(m: == 형광펜, ** 굵게, __ 밑줄), 이미 꾸며져 있으면 지운다.
 * - 한 줄 안 일부: 그 글자만 감싼다
 * - 여러 줄이나 표 줄: 줄마다 (표는 칸마다) 감싼다 → 표 행 전체
 * 결과: [새 본문, 새 고른 시작, 새 고른 끝]. 고른 글자가 없으면 null.
 */
export function toggleDeco(body: string, start: number, end: number, m: Deco = "=="): [string, number, number] | null {
  if (start >= end) return null;
  const picked = body.slice(start, end);
  const n = m.length;

  // 한 줄 안 일부 (표 칸 경계 "|"가 없을 때)
  if (!picked.includes("\n") && !picked.includes("|")) {
    // 이미 꾸민 글자의 안쪽을 골랐으면 지운다
    if (body.slice(start - n, start) === m && body.slice(end, end + n) === m) {
      return [body.slice(0, start - n) + picked + body.slice(end + n), start - n, end - n];
    }
    if (isMarked(picked, m)) {
      const inner = unmarkCell(picked, m);
      return [body.slice(0, start) + inner + body.slice(end), start, start + inner.length];
    }
    const line = body.slice(body.lastIndexOf("\n", start - 1) + 1, end);
    if (!isTableLine(line) || picked.trim()) {
      const marked = `${m}${picked}${m}`;
      return [body.slice(0, start) + marked + body.slice(end), start, start + marked.length];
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
