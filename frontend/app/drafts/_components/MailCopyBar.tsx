"use client";
// B2-04 [복사] (KHW, 2차 미팅 12/2).
// - [복사]: 메일 HTML(표·글자 링크: 제조사명·검사지시 제목·"출처") + 일반 글을 함께 복사한다. Gmail 새 메일에 붙이면 표·링크가 그대로 들어간다.
// HTML은 서버(send/mail_html.py)가 만든다. 본문에 있는 글을 그대로 보내므로 저장 전 고친 글도 반영된다.
// 12/8 KHW: ② 메일 확인·승인 화면은 위쪽 버튼 줄에서 copyMail·copyResultText를 쓴다.
//   메일 모양은 MailEditView가 그린다 (12/10: 쓰는 곳이 없던 MailPreview는 뺐다).
//   예전 아래쪽 버튼 줄(MailCopyBar 부품)은 쓰는 곳이 없어 12/8 정리 때 뺐다.
import { getDraftHtml } from "../../../lib/api/b2/drafts";

const TEXT = {
  show: "메일 모양 보기",
  copied: "메일 모양 그대로(표·링크 포함) 복사했어요. Gmail 새 메일에 붙여 넣어 주세요.",
  copiedText: "이 브라우저에서는 표·링크째 복사가 안 돼 글자만 복사했어요. 표가 깨지면 [메일 모양 보기]에서 직접 골라 복사해 주세요.",
  copyFailed: "복사하지 못했어요. [메일 모양 보기]를 열고 직접 골라 복사해 주세요.",
  loading: "메일 모양을 만드는 중…",
  previewFailed: "메일 모양을 만들지 못했어요",
  previewNote: "실제 메일과 거의 같은 모양이에요. 받는 쪽 메일 프로그램에 따라 표 폭·글꼴은 조금 다를 수 있어요. 제조사명·검사지시 제목·출처 글자를 누르면 원문이 새 창으로 열려요.",
};

/** 클립보드 API(text/html)가 안 되는 화면(내장 브라우저 등)용: 숨긴 칸에 HTML을 넣고 골라 복사한다. */
function copyHtmlBySelection(html: string): boolean {
  const box = document.createElement("div");
  box.innerHTML = html;
  box.style.position = "fixed";
  box.style.left = "-9999px";
  document.body.appendChild(box);
  const range = document.createRange();
  range.selectNodeContents(box);
  const sel = window.getSelection();
  sel?.removeAllRanges();
  sel?.addRange(range);
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  sel?.removeAllRanges();
  box.remove();
  return ok;
}

async function copyPlain(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    area.remove();
    return ok;
  }
}

/** 표·링크째 복사. 결과: "html"(표·링크째) / "text"(글자만) / "fail". */
export async function copyMail(draftId: number, body: string): Promise<"html" | "text" | "fail"> {
  let html: string;
  // 글자만 붙는 곳(메모장 등)용: 서버가 [글자](주소)·==·**·표 기호를 정리한 글 (12/8 미팅 뒤)
  let text: string;
  try {
    ({ html, text } = await getDraftHtml(draftId, body));
  } catch {
    return (await copyPlain(body)) ? "text" : "fail";
  }
  if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
    try {
      await navigator.clipboard.write([
        new ClipboardItem({
          "text/html": new Blob([html], { type: "text/html" }),
          "text/plain": new Blob([text], { type: "text/plain" }),
        }),
      ]);
      return "html";
    } catch {
      // 권한이 없으면 아래 방법으로
    }
  }
  if (copyHtmlBySelection(html)) return "html";
  return (await copyPlain(text)) ? "text" : "fail";
}

/** 복사 결과 안내 문구 */
export function copyResultText(r: "html" | "text" | "fail"): string {
  return r === "html" ? TEXT.copied : r === "text" ? TEXT.copiedText : TEXT.copyFailed;
}
