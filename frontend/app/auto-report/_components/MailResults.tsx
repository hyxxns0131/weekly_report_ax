"use client";
// 만든 메일 미리보기 (12/11 HS): 위에 받는 사람 고르기(담당자용 1통 + 고객사별), 아래 메일 쓰기 창 모양.
// 본문은 보고서·메일 탭과 같은 HTML이지만 고칠 수 없다. 고치기는 버튼으로 보고서·메일 / 자료 선별 탭으로.
// 기존 b2 API(초안 목록·메일 HTML)와 b1 고객사 이름 API를 읽기만 한다.

import { useEffect, useState } from "react";
import { AiBadge, Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import { getCustomers } from "../../../lib/api/b1/settings";
import { getDraftHtml, getDrafts } from "../../../lib/api/b2/drafts";
import type { AutoJob, MailDraft } from "../../../lib/types/core";

const DROPPED = "이번 주 안내 대상에서 빠짐";
// 메일 모양 (보고서·메일 탭 MailEditView와 같게): 앱 표 꾸밈을 되돌리고 머릿줄은 메일과 같은 연두색
const HEAD_BG = "#e2efda"; // 서버 send/mail_html.py HEAD_BG와 같은 값
const CSS = `
.arv table,.arv thead,.arv tbody,.arv tr,.arv th,.arv td,.arv a{all:revert}
.arv tbody tr:hover td{all:revert}
.arv th{background-color:${HEAD_BG} !important}
.arv th[bgcolor="#ffff00"]{background-color:#ffff00 !important}
`;
const TEXT = {
  title: (n: number) => `메일 미리보기 ${n}통`,
  lead: "받는 사람을 눌러 메일을 미리 봐요. 이 화면에서는 고칠 수 없어요. 아래 버튼으로 고치는 탭으로 가요.",
  window: "메일 미리보기",
  to: "받는 사람",
  subject: "제목",
  toStaff: "담당자용 주간 요약 (모든 법령·관련 화주)",
  toCustomer: "고객사 안내 메일 (이 고객사 관련 내용만)",
  warnTitle: "확인할 경고가 있어요",
  inGmail: "임시보관함에 있음",
  editMail: "메일 내용 고치기 (보고서·메일 탭)",
  editJudge: "관련/무관·고객사 판단 고치기 (자료 선별·고객사 매칭 탭)",
  readOnly: "고친 뒤 [메일 한 번에 만들기]를 다시 누르면 여기에도 반영돼요",
};
// 메일 창 모양 (12/11 HS: 보고서·메일 탭과 구분되게 메일 쓰기 창처럼)
const WIN = { page: "#3b5b8f", bar: "#1ea7f2", line: "#c9cfe3", text: "#3d4a66" };
const ROW = {
  display: "flex",
  alignItems: "baseline",
  gap: 12,
  padding: "10px 0",
  borderBottom: `1px solid ${WIN.line}`,
  fontSize: 14,
  flexWrap: "wrap",
} as const;
const KEY = { color: WIN.text, fontWeight: 700, minWidth: 72 } as const;
const BTN = {
  display: "inline-block",
  padding: "9px 16px",
  borderRadius: 999,
  fontSize: 14,
  fontWeight: 700,
  textDecoration: "none",
  color: WIN.text,
  background: "#fff",
  border: `1px solid ${WIN.line}`,
} as const;
const STATUS: Record<string, { tone: "muted" | "info" | "success"; word: string }> = {
  draft: { tone: "muted", word: "승인 전" },
  approved: { tone: "info", word: "승인됨" },
  sent: { tone: "success", word: "보냄" },
};

// 승인한 메일의 경고는 AI가 정리하고 확인한 것으로 본다 (12/11 HS: 이 탭은 승인까지 자동)
function warned(d: MailDraft): boolean {
  return d.status === "draft" && d.warnings.length > 0;
}

function dropped(d: MailDraft): boolean {
  return d.warnings.some((w) => w.startsWith(DROPPED));
}

export type SelectedMail = { label: string; body: string };

export function MailResults({
  runId,
  reload,
  job,
  onCount,
  onSelect,
}: {
  runId: number;
  reload: number;
  job: AutoJob | null;
  onCount: (n: number) => void;
  onSelect?: (mail: SelectedMail | null) => void; // 위 섹션 칸 1~4를 고른 메일 기준으로 (12/11 HS)
}) {
  const [drafts, setDrafts] = useState<MailDraft[]>([]);
  const [names, setNames] = useState<Record<string, string>>({});
  const [sel, setSel] = useState<number | null>(null);
  const [html, setHtml] = useState<string>("");

  useEffect(() => {
    getDrafts(runId)
      .then((rows) => {
        const shown = rows.filter((d) => !dropped(d));
        setDrafts(shown);
        onCount(shown.filter((d) => d.status !== "sent" && (d.status === "approved" || d.warnings.length === 0)).length);
        setSel((old) => (old !== null && shown.some((d) => d.id === old) ? old : (shown[0]?.id ?? null)));
      })
      .catch(() => setDrafts([]));
    getCustomers()
      .then((rows) => setNames(Object.fromEntries(rows.map((r) => [r.customer_id, r.display_name]))))
      .catch(() => setNames({}));
  }, [runId, reload, onCount]);

  useEffect(() => {
    if (sel === null) return;
    getDraftHtml(sel)
      .then((r) => setHtml(r.html))
      .catch(() => setHtml(""));
  }, [sel, reload]);

  const picked = drafts.find((d) => d.id === sel) ?? null;
  const pickedLabel = picked
    ? picked.kind === "staff_summary"
      ? "담당자용 주간 요약"
      : `${names[picked.customer_id ?? ""] ?? picked.customer_id ?? "고객사"} 안내 메일`
    : "";
  const pickedBody = picked ? (picked.final_body ?? picked.ai_body ?? "") : "";
  useEffect(() => {
    onSelect?.(picked ? { label: pickedLabel, body: pickedBody } : null);
  }, [onSelect, picked?.id, pickedLabel, pickedBody]); // eslint-disable-line react-hooks/exhaustive-deps

  if (drafts.length === 0) {
    return <p style={{ color: color.muted }}>아직 만든 메일이 없어요. 위의 [메일 한 번에 만들기]를 눌러 주세요.</p>;
  }
  const current = drafts.find((d) => d.id === sel) ?? null;
  const who = (d: MailDraft) =>
    d.kind === "staff_summary" ? "담당자" : (names[d.customer_id ?? ""] ?? d.customer_id ?? "고객사");
  const label = (d: MailDraft) => (d.kind === "staff_summary" ? "담당자용 주간 요약" : `${who(d)} 안내 메일`);

  return (
    <>
      <h2 style={{ fontSize: 17, margin: "0 0 10px", display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        {TEXT.title(drafts.length)} <AiBadge />
        {job?.tip_auto && <Badge tone="info">오늘의 팁: {job.tip_title} (무작위)</Badge>}
      </h2>
      <p style={{ margin: "0 0 10px", fontSize: 12, color: color.muted }}>{TEXT.lead}</p>
      {/* 받는 사람 고르기: 담당자용 1통 + 고객사별 */}
      <div role="tablist" style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
        {drafts.map((d) => {
          const on = d.id === sel;
          return (
            <button
              key={d.id}
              type="button"
              role="tab"
              aria-selected={on}
              onClick={() => setSel(d.id)}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 6,
                padding: "8px 14px",
                borderRadius: 999,
                cursor: "pointer",
                fontSize: 14,
                fontWeight: on ? 700 : 500,
                background: on ? WIN.bar : "#fff",
                color: on ? "#fff" : WIN.text,
                border: `1px solid ${on ? WIN.bar : WIN.line}`,
              }}
            >
              <span aria-hidden>{d.kind === "staff_summary" ? "👤" : "🏢"}</span>
              {label(d)}
              {warned(d) && <span title={TEXT.warnTitle} aria-label={TEXT.warnTitle}>⚠</span>}
              {d.gmail_draft_id && <span title={TEXT.inGmail} aria-label={TEXT.inGmail}>✉</span>}
            </button>
          );
        })}
      </div>

      {current && (
        <div style={{ background: WIN.page, borderRadius: 16, padding: 18 }}>
          <div style={{ background: "#fff", borderRadius: 12, overflow: "hidden", boxShadow: "0 8px 24px rgba(20,40,90,.25)" }}>
            {/* 메일 창 머리 */}
            <div style={{ background: WIN.bar, color: "#fff", padding: "12px 18px", display: "flex", alignItems: "center", gap: 10 }}>
              <span aria-hidden style={{ fontSize: 20 }}>✉</span>
              <b style={{ fontSize: 16 }}>{TEXT.window}</b>
              <span style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
                <Badge tone={STATUS[current.status]?.tone ?? "muted"}>{STATUS[current.status]?.word ?? current.status}</Badge>
                {current.gmail_draft_id && <Badge tone="success">{TEXT.inGmail}</Badge>}
              </span>
            </div>
            {/* 받는 사람 · 제목 */}
            <div style={{ padding: "0 20px" }}>
              <div style={ROW}>
                <span style={KEY}>{TEXT.to}</span>
                <span>{who(current)}</span>
                <span style={{ color: color.muted, fontSize: 12 }}>
                  {current.kind === "staff_summary" ? TEXT.toStaff : TEXT.toCustomer}
                </span>
              </div>
              <div style={ROW}>
                <span style={KEY}>{TEXT.subject}</span>
                <b>{current.subject}</b>
              </div>
            </div>
            {warned(current) && (
              <div style={{ margin: "10px 20px 0", padding: "8px 10px", borderRadius: 8, background: "#fff8e1", fontSize: 12, color: color.warning }}>
                ⚠ {current.warnings.join(" · ")}
              </div>
            )}
            {/* 본문 (읽기 전용) */}
            <style>{CSS}</style>
            {/* 서버가 글자를 모두 막아(escape) 만든 메일 HTML (보고서·메일 탭과 같은 /drafts/{id}/html) */}
            <div
              className="arv"
              style={{ padding: "16px 20px", maxHeight: 640, overflow: "auto", borderBottom: `1px solid ${WIN.line}` }}
              dangerouslySetInnerHTML={{ __html: html }}
            />
            {/* 아래 줄: 고치기는 다른 탭에서 */}
            <div style={{ padding: "12px 20px", display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
              <a href={`/drafts/?step=draft&draft=${current.id}`} style={{ ...BTN, background: WIN.bar, color: "#fff", border: "none" }}>
                ✏ {TEXT.editMail}
              </a>
              <a href="/collect/" style={BTN}>
                ⚖ {TEXT.editJudge}
              </a>
              <span style={{ marginLeft: "auto", color: color.muted, fontSize: 12 }}>{TEXT.readOnly}</span>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
