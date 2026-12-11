"use client";
// B2-08 지난 담당자용 요약 메일 이력 (KHW, 12/10 SAMC 7번 답 "프로그램 안에서도 이력 확인").
// 주마다 한 줄: 주차 · 보고 기간 · 마감 · 드라이브 저장(열기). [본문 보기]는 그 주 초안을 메일 모양(HTML)으로
// 바꿔 읽어 드라이브가 안 돼도 볼 수 있다. 드라이브 저장은 이번 주 현황의 [이번 주 마감] 때 자동으로 한다.
import { useState, type SyntheticEvent } from "react";
import { color } from "../../../components/ui/tokens";
import { getDraftHtml } from "../../../lib/api/b2/drafts";
import { getArchiveHistory } from "../../../lib/api/b2/send";
import type { ArchiveHistoryItem } from "../../../lib/types/b2";

// 메일 모양 (MailEditView·보고서 자동 생성 MailResults와 같게): 앱 표 꾸밈(globals.css의 th 투명·회색 글자)을
// 되돌리고 머리줄은 메일과 같은 연두색으로 칠한다.
const HEAD_BG = "#e2efda"; // 서버 send/mail_html.py HEAD_BG와 같은 값
const CSS = `
.smh table,.smh thead,.smh tbody,.smh tr,.smh th,.smh td,.smh a{all:revert}
.smh tbody tr:hover td{all:revert}
.smh th{background-color:${HEAD_BG} !important}
.smh th[bgcolor="#ffff00"]{background-color:#ffff00 !important}
`;

const TEXT = {
  title: "📚 지난 담당자용 요약 메일",
  help: "주마다 담당자에게 보낸 요약 메일이에요. 이번 주 현황에서 [이번 주 마감]을 누르면 그 주 메일이 구글 드라이브 주 폴더에도 저장돼요.",
  loading: "불러오는 중…",
  loadFailed: "이력을 불러오지 못했어요",
  empty: "아직 이력이 없어요.",
  closed: (by: string, at: string) => `마감 ${at.slice(0, 16).replace("T", " ")} · ${by}`,
  notClosed: "마감 전",
  noMail: "담당자용 요약 메일 없음",
  status: { draft: "승인 전", approved: "승인함", sent: "보냄" } as Record<string, string>,
  driveOpen: "📁 드라이브에서 열기",
  driveFailed: "⚠ 드라이브 저장 실패",
  driveNone: "드라이브 저장 전",
  show: "본문 보기",
  hide: "본문 접기",
  bodyFailed: "본문을 불러오지 못했어요",
};

function Row({ item }: { item: ArchiveHistoryItem }) {
  const [body, setBody] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function toggle() {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    if (body !== null || item.draft_id === null) return;
    try {
      // 메일 미리보기·[복사]와 같은 변환(send/mail_html.py): 표·"출처" 링크가 메일 모양으로 보인다
      setBody((await getDraftHtml(item.draft_id)).html);
    } catch (e) {
      setError(e instanceof Error ? e.message : TEXT.bodyFailed);
    }
  }

  const a = item.archive;
  return (
    <li style={{ padding: "10px 14px", borderRadius: 12, background: color.frame }}>
      <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", fontSize: 14 }}>
        <strong>{item.week_label}</strong>
        <span style={{ color: color.muted }}>{item.shown_start} ~ {item.shown_end}</span>
        <span style={{ color: color.muted }}>
          {item.closed_at ? TEXT.closed(item.closed_by ?? "", item.closed_at) : TEXT.notClosed}
        </span>
        {item.draft_id === null ? (
          <span style={{ color: color.muted }}>{TEXT.noMail}</span>
        ) : (
          <>
            <span style={{ color: item.status === "sent" ? color.success : color.muted }}>
              {TEXT.status[item.status ?? ""] ?? item.status}
            </span>
            {a?.error ? (
              <span style={{ color: color.danger }} title={a.error}>{TEXT.driveFailed}</span>
            ) : a?.link ? (
              <a href={a.link} target="_blank" rel="noreferrer">{TEXT.driveOpen}</a>
            ) : (
              <span style={{ color: color.muted }}>{TEXT.driveNone}</span>
            )}
            <button type="button" style={{ marginLeft: "auto" }} onClick={() => void toggle()}>
              {open ? TEXT.hide : TEXT.show}
            </button>
          </>
        )}
      </div>
      {open && (
        <div style={{ marginTop: 8 }}>
          {item.subject && <p style={{ margin: "0 0 6px", fontSize: 13 }}><strong>제목:</strong> {item.subject}</p>}
          {error ? (
            <p style={{ color: color.danger, fontSize: 13 }}>{error}</p>
          ) : body === null ? (
            <p style={{ color: color.muted, fontSize: 13 }}>{TEXT.loading}</p>
          ) : (
            // 서버가 글자를 모두 막아(escape) 만든 메일 HTML (MailEditView 미리보기와 같음)
            <div className="smh" style={{ maxHeight: 360, overflow: "auto", padding: 12, background: color.surface, border: `1px solid ${color.border}`, borderRadius: 10 }}
              dangerouslySetInnerHTML={{ __html: body }} />
          )}
        </div>
      )}
    </li>
  );
}

export function StaffMailHistory() {
  const [items, setItems] = useState<ArchiveHistoryItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  // 펼칠 때마다 새로 읽는다 (방금 마감·저장한 주도 보이게)
  function onToggle(e: SyntheticEvent<HTMLDetailsElement>) {
    if (!e.currentTarget.open) return;
    setError(null);
    getArchiveHistory()
      .then(setItems)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : TEXT.loadFailed));
  }

  return (
    <details className="white-card" onToggle={onToggle} style={{ marginTop: 20, padding: "14px 20px" }}>
      <summary style={{ cursor: "pointer", fontWeight: 700 }}>{TEXT.title}</summary>
      <style>{CSS}</style>
      <p style={{ margin: "8px 0 12px", fontSize: 13, color: color.muted }}>{TEXT.help}</p>
      {error ? (
        <p style={{ color: color.danger }}>{error}</p>
      ) : items === null ? (
        <p style={{ color: color.muted }}>{TEXT.loading}</p>
      ) : items.length === 0 ? (
        <p style={{ color: color.muted }}>{TEXT.empty}</p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 8 }}>
          {items.map((it) => <Row key={it.run_id} item={it} />)}
        </ul>
      )}
    </details>
  );
}
