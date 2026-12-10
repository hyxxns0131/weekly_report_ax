"use client";
// 만든 메일: 왼쪽 목록(담당자용 1통 + 고객사별), 오른쪽 메일 모양 미리보기 (보고서·메일 탭과 같은 HTML).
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
const STATUS: Record<string, { tone: "muted" | "info" | "success"; word: string }> = {
  draft: { tone: "muted", word: "승인 전" },
  approved: { tone: "info", word: "승인됨" },
  sent: { tone: "success", word: "보냄" },
};

function dropped(d: MailDraft): boolean {
  return d.warnings.some((w) => w.startsWith(DROPPED));
}

export function MailResults({
  runId,
  reload,
  job,
  onCount,
}: {
  runId: number;
  reload: number;
  job: AutoJob | null;
  onCount: (n: number) => void;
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

  if (drafts.length === 0) {
    return <p style={{ color: color.muted }}>아직 만든 메일이 없어요. 위의 [메일 한 번에 만들기]를 눌러 주세요.</p>;
  }
  const current = drafts.find((d) => d.id === sel) ?? null;
  const label = (d: MailDraft) =>
    d.kind === "staff_summary" ? "담당자용 주간 요약" : `${names[d.customer_id ?? ""] ?? d.customer_id} 안내 메일`;

  return (
    <>
      <h2 style={{ fontSize: 17, margin: "0 0 10px", display: "flex", gap: 8, alignItems: "center" }}>
        만든 메일 {drafts.length}통 <AiBadge />
        {job?.tip_auto && <Badge tone="info">오늘의 팁: {job.tip_title} (무작위)</Badge>}
      </h2>
      <div style={{ display: "grid", gridTemplateColumns: "minmax(220px, 300px) 1fr", gap: 14 }}>
        <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 8, alignContent: "start" }}>
          {drafts.map((d) => (
            <li key={d.id}>
              <button
                type="button"
                onClick={() => setSel(d.id)}
                style={{
                  width: "100%",
                  textAlign: "left",
                  padding: 12,
                  borderRadius: 10,
                  cursor: "pointer",
                  background: d.id === sel ? color.primarySoft : color.surface,
                  border: `1px solid ${d.id === sel ? color.primary : color.border}`,
                }}
              >
                <div style={{ fontWeight: 700 }}>{label(d)}</div>
                <div style={{ marginTop: 4, display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <Badge tone={STATUS[d.status]?.tone ?? "muted"}>{STATUS[d.status]?.word ?? d.status}</Badge>
                  {d.gmail_draft_id && <Badge tone="success">임시보관함에 있음</Badge>}
                </div>
                {d.warnings.length > 0 && (
                  <div style={{ marginTop: 6, padding: 6, borderRadius: 8, background: "#fff8e1", fontSize: 12, color: color.warning }}>
                    ⚠ {d.warnings.join(" · ")}
                  </div>
                )}
              </button>
            </li>
          ))}
        </ul>
        <div style={{ border: `1px solid ${color.border}`, borderRadius: 12, overflow: "auto", maxHeight: 760, background: "#fff" }}>
          <div style={{ padding: "12px 16px", borderBottom: `1px solid ${color.border}`, fontSize: 14 }}>
            <div><span style={{ color: color.muted }}>제목</span> <b>{current?.subject}</b></div>
            <div style={{ marginTop: 4, color: color.muted, fontSize: 12 }}>
              {current ? label(current) : ""} · 보고서·메일 탭의 메일 모양과 같아요
            </div>
          </div>
          <style>{CSS}</style>
          {/* 서버가 글자를 모두 막아(escape) 만든 메일 HTML (보고서·메일 탭과 같은 /drafts/{id}/html) */}
          <div className="arv" style={{ padding: 16 }} dangerouslySetInnerHTML={{ __html: html }} />
        </div>
      </div>
      <p style={{ fontSize: 12, color: color.muted }}>
        본문을 고치려면 <a href="/drafts/">보고서·메일</a> 탭에서 고쳐 주세요.
      </p>
    </>
  );
}
