// 메일 모양 칸·줄을 그 자리에서 고친 뒤(contentEditable), 화면 글 → 본문 글로 되돌리기 (12/9 KHW: 고치는 동안 글자가 움직이지 않게).
// 서버 send/mail_html.py가 그리는 모양의 반대: <b>→**, <u>→__, 노란 바탕 span→==, <a href>→[글자](주소), <br>→줄바꿈.
// 브라우저가 고치는 중에 넣는 <strong>·<i>·글자 스타일(굵게·밑줄·바탕색)도 같은 뜻으로 읽는다.

const YELLOW = /^(#ffff00|#ff0|yellow|rgb\(255,\s*255,\s*0\))$/i;

function wrap(inner: string, m: string): string {
  if (!inner.trim()) return inner;
  // 꾸밈 표시는 글자에 붙여야 서버가 읽는다: 앞뒤 띄어쓰기는 표시 밖으로
  const lead = inner.match(/^\s*/)?.[0] ?? "";
  const tail = inner.match(/\s*$/)?.[0] ?? "";
  return `${lead}${m}${inner.trim()}${m}${tail}`;
}

function walk(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return (node.textContent ?? "").replace(/ /g, " ");
  if (!(node instanceof HTMLElement)) return "";
  const tag = node.tagName.toLowerCase();
  if (tag === "br") return "\n";
  let inner = Array.from(node.childNodes).map(walk).join("");
  if (tag === "a") {
    const href = node.getAttribute("href") ?? "";
    // 링크 글자를 다 지웠으면 링크도 빠진다 (부른 쪽에서 링크 수를 세어 묻는다)
    if (!inner.trim() || !/^https?:\/\//.test(href)) return inner;
    return `[${inner.replace(/\n/g, " ").replace(/\[/g, "(").replace(/\]/g, ")")}](${href})`;
  }
  const st = node.style;
  if (tag === "b" || tag === "strong" || st.fontWeight === "bold" || Number(st.fontWeight) >= 600) inner = wrap(inner, "**");
  if (tag === "u" || st.textDecoration.includes("underline") || st.textDecorationLine.includes("underline")) inner = wrap(inner, "__");
  if (tag === "mark" || YELLOW.test(st.backgroundColor.trim())) inner = wrap(inner, "==");
  if (tag === "div" || tag === "p") return `\n${inner}`; // 브라우저가 줄을 div로 나누는 경우
  return inner;
}

/** 고친 칸·줄(요소 안쪽) → 본문 글. 칸 안 줄바꿈은 \n (부른 쪽에서 " // "로). */
export function domToText(el: HTMLElement): string {
  return Array.from(el.childNodes).map(walk).join("").replace(/^\n/, "").replace(/\n+$/, "");
}

/** 요소 안 링크 수 (글자가 남은 것만). */
export const linkCountIn = (el: HTMLElement): number =>
  Array.from(el.querySelectorAll("a[href]")).filter((a) => (a.textContent ?? "").trim()).length;
