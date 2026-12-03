"use client";
// B2-04 [복사]·[메일 모양 보기] (KHW, 2차 미팅 12/2).
// - [복사]: 메일 HTML(표·"출처" 글자 링크) + 일반 글을 함께 복사한다. Gmail 새 메일에 붙이면 표·링크가 그대로 들어간다.
// - [메일 모양 보기]: 같은 HTML을 실제 메일처럼 아래에 보여 준다.
// HTML은 서버(send/mail_html.py)가 만든다. 글상자에 있는 글을 그대로 보내므로 저장 전 고친 글도 반영된다.
import { useEffect, useState } from "react";
import { color } from "../../../components/ui/tokens";
import { getDraftHtml } from "../../../lib/api/b2/drafts";

const TEXT = {
  copy: "복사",
  show: "메일 모양 보기",
  hide: "메일 모양 닫기",
  hint: "Gmail 새 메일에 붙여 넣으면 표·링크가 그대로 들어갑니다.",
  copied: "메일 모양 그대로(표·링크 포함) 복사했어요. Gmail 새 메일에 붙여 넣어 주세요.",
  copiedText: "이 브라우저에서는 표·링크째 복사가 안 돼 글자만 복사했어요. 표가 깨지면 [메일 모양 보기]에서 직접 골라 복사해 주세요.",
  copyFailed: "복사하지 못했어요. [메일 모양 보기]를 열고 직접 골라 복사해 주세요.",
  loading: "메일 모양을 만드는 중…",
  previewFailed: "메일 모양을 만들지 못했어요",
  previewNote: "실제 메일과 거의 같은 모양이에요. 받는 쪽 메일 프로그램에 따라 표 폭·글꼴은 조금 다를 수 있어요. 출처 글자를 누르면 새 창으로 열려요.",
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
async function copyMail(draftId: number, body: string): Promise<"html" | "text" | "fail"> {
  let html: string;
  try {
    html = (await getDraftHtml(draftId, body)).html;
  } catch {
    return (await copyPlain(body)) ? "text" : "fail";
  }
  if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
    try {
      await navigator.clipboard.write([
        new ClipboardItem({
          "text/html": new Blob([html], { type: "text/html" }),
          "text/plain": new Blob([body], { type: "text/plain" }),
        }),
      ]);
      return "html";
    } catch {
      // 권한이 없으면 아래 방법으로
    }
  }
  if (copyHtmlBySelection(html)) return "html";
  return (await copyPlain(body)) ? "text" : "fail";
}

export function MailCopyBar({ draftId, body }: { draftId: number; body: string }) {
  const [msg, setMsg] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [html, setHtml] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMsg(null);
    setOpen(false);
  }, [draftId]);

  // 미리보기가 열려 있으면 글을 고칠 때마다(잠깐 멈춘 뒤) 다시 만든다.
  useEffect(() => {
    if (!open) return;
    let alive = true;
    const timer = setTimeout(() => {
      getDraftHtml(draftId, body)
        .then((r) => {
          if (!alive) return;
          setHtml(r.html);
          setError(null);
        })
        .catch((e: unknown) => {
          if (alive) setError(`${TEXT.previewFailed}: ${e instanceof Error ? e.message : ""}`);
        });
    }, 400);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [open, draftId, body]);

  async function onCopy() {
    const r = await copyMail(draftId, body);
    setMsg(r === "html" ? TEXT.copied : r === "text" ? TEXT.copiedText : TEXT.copyFailed);
  }

  // 출처 링크는 미리보기 안이 아니라 새 창으로 연다
  const srcDoc = html ? html.replace("<head>", '<head><base target="_blank">') : "";

  return (
    <div style={{ marginTop: 8 }}>
      <button type="button" onClick={onCopy}>{TEXT.copy}</button>{" "}
      <button type="button" onClick={() => setOpen((v) => !v)}>{open ? TEXT.hide : TEXT.show}</button>
      <span style={{ marginLeft: 8, fontSize: 13, color: color.muted }}>{TEXT.hint}</span>
      {msg && <p style={{ margin: "6px 0 0", fontSize: 13, color: color.muted }}>{msg}</p>}
      {open && (
        <div style={{ marginTop: 8 }}>
          <p style={{ margin: "0 0 4px", fontSize: 13, color: color.muted }}>{TEXT.previewNote}</p>
          {error ? (
            <p style={{ color: color.danger }}>{error}</p>
          ) : html ? (
            <iframe
              title={TEXT.show}
              srcDoc={srcDoc}
              sandbox="allow-popups allow-popups-to-escape-sandbox"
              style={{ width: "100%", height: 560, border: `1px solid ${color.border}`, borderRadius: 10, background: "#fff" }}
            />
          ) : (
            <p style={{ color: color.muted }}>{TEXT.loading}</p>
          )}
        </div>
      )}
    </div>
  );
}
