// 메일 모양에서 바로 고치기(3단계, 12/8 미팅): 링크가 든 줄·칸을 고칠 때 주소를 숨기고 글자만 보여 준다.
// 본문에는 "[글자](주소)"로 적히지만(서버 send/mail_html.py 규칙), 담당자는 메일에 보이는 글자만 고친다.
// 고친 뒤에는 바뀐 자리를 비교해 링크를 다시 씌운다:
//   - 링크 글자 안쪽만 고치면(회사 이름 고치기 등) 그 링크는 새 글자에 그대로 걸린다
//   - 링크 글자를 통째로 지우거나, 링크 경계에 걸쳐 고치면 그 링크는 빠진다 → lost로 알려 준다

// 서버 mail_html._NAMED와 같은 모양: 글자 안에 대괄호 한 단계까지 허용
const NAMED = /\[((?:[^[\]\n]|\[[^[\]\n]*\])+)\]\((https?:\/\/[^\s<>"'()]+)\)/g;

interface Span { start: number; end: number; url: string }

/** 원문 → [고칠 글(링크 글자만), 글 속 링크 자리] */
function split(raw: string): [string, Span[]] {
  const spans: Span[] = [];
  let text = "";
  let last = 0;
  for (const m of raw.matchAll(NAMED)) {
    const at = m.index ?? 0;
    text += raw.slice(last, at);
    spans.push({ start: text.length, end: text.length + m[1].length, url: m[2] });
    text += m[1];
    last = at + m[0].length;
  }
  return [text + raw.slice(last), spans];
}

/** 고칠 때 보여 줄 글: 링크는 글자만. */
export const toEditText = (raw: string): string => split(raw)[0];

/** 이 글에 링크가 몇 개 있는지. */
export const linkCount = (raw: string): number => split(raw)[1].length;

/** 링크가 걸린 글자들 (고치는 칸 아래 "이 글자에 원문 링크가 걸려 있어요" 안내에 쓴다). */
export function linkNames(raw: string): string[] {
  const [text, spans] = split(raw);
  return spans.map((s) => text.slice(s.start, s.end));
}

/**
 * 고친 글 → 본문에 넣을 글 (링크를 다시 씌운다).
 * 바뀐 곳 = 앞에서부터 같은 글자 수(pre)와 뒤에서부터 같은 글자 수(suf)를 뺀 가운데.
 */
export function fromEditText(raw: string, edited: string): { text: string; lost: number } {
  const [before, spans] = split(raw);
  if (spans.length === 0) return { text: edited, lost: 0 };
  let pre = 0;
  while (pre < before.length && pre < edited.length && before[pre] === edited[pre]) pre += 1;
  let suf = 0;
  while (suf < before.length - pre && suf < edited.length - pre && before[before.length - 1 - suf] === edited[edited.length - 1 - suf]) suf += 1;
  const oldEnd = before.length - suf; // 바뀐 곳 끝 (옛 글 기준)
  const delta = edited.length - before.length;
  const kept: Span[] = [];
  let lost = 0;
  // 링크 글자 바로 뒤에 붙여 쓴 글(예: "A사 제조" → "A사 제조공장")은 링크 글자로 본다. 띄어 쓰고 쓴 글은 링크 밖
  const added = edited.slice(pre, edited.length - suf);
  const extendsEnd = (s: Span) => oldEnd === pre && s.end === pre && added !== "" && !/^\s/.test(added);
  for (const s of spans) {
    if (extendsEnd(s)) kept.push({ ...s, end: s.end + delta });
    else if (s.end <= pre) kept.push(s); // 바뀐 곳보다 앞
    else if (s.start >= oldEnd) kept.push({ ...s, start: s.start + delta, end: s.end + delta }); // 뒤 → 밀린 만큼
    else if (s.start <= pre && s.end >= oldEnd) kept.push({ ...s, end: s.end + delta }); // 링크 글자 안쪽만 바뀜
    else lost += 1; // 링크 경계에 걸쳐 바뀜
  }
  let out = "";
  let at = 0;
  for (const s of kept) {
    // 링크 글자 안 줄바꿈은 띄어쓰기로: 칸 안 줄바꿈(" // ")이 링크 속에 들면 서버가 칸을 먼저 잘라 링크가 깨진다
    const name = edited.slice(s.start, s.end).replace(/\s*\n\s*/g, " ");
    if (!name.trim()) {
      lost += 1; // 글자를 모두 지운 링크
      continue;
    }
    // 글자 속 대괄호는 링크 모양을 깨지 않게 둥근 괄호로 (서버 section1_unfit.linked와 같은 생각)
    const safe = /^(?:[^[\]\n]|\[[^[\]\n]*\])+$/.test(name) ? name : name.replace(/\[/g, "(").replace(/\]/g, ")");
    out += `${edited.slice(at, s.start)}[${safe}](${s.url})`;
    at = s.end;
  }
  return { text: out + edited.slice(at), lost };
}
