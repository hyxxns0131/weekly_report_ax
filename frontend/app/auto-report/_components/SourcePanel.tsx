"use client";
// 어떤 자료를 불러왔는지: 출처별 수집 현황(자료 선별 탭 출처 표와 같은 값) + 가져온 원문 목록.
// 12/10 HS: 최신 원문·메모 칸은 빼고, 가져온 자료 목록은 접어 둔다(눌러서 펼침) → 칸이 짧아진다.
// 12/11 HS: 진행 단계(steps)는 왼쪽, 출처별 수집 현황은 오른쪽에 나란히. 좁은 화면에서는 위아래로.
// b1 API를 읽기만 한다 (값을 바꾸지 않는다).

import { type ReactNode, useEffect, useState } from "react";
import { AiBadge, Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import { getItems, getSourceStatus } from "../../../lib/api/b1/collect";
import type { ItemRow, SourceStatus } from "../../../lib/types/b1";
import type { Label } from "../../../lib/types/core";

const STATUS: Record<SourceStatus["status"], { tone: "success" | "danger" | "muted" | "warning"; word: string }> = {
  ok: { tone: "success", word: "✓ 수집" },
  failed: { tone: "danger", word: "✕ 실패 → 수동 업로드" },
  manual: { tone: "warning", word: "수동 업로드" },
  off: { tone: "muted", word: "꺼짐" },
  waiting: { tone: "muted", word: "○ 대기" },
};
const LABEL: Record<Label, { tone: "success" | "muted" | "warning"; word: string }> = {
  relevant: { tone: "success", word: "관련" },
  irrelevant: { tone: "muted", word: "무관" },
  review_needed: { tone: "warning", word: "검토 필요" },
};
const ORDER: Record<Label, number> = { relevant: 0, review_needed: 1, irrelevant: 2 };

const md = (s: string | null) => (s ? `${Number(s.slice(5, 7))}/${Number(s.slice(8, 10))}` : "");
const hm = (s: string | null) => (s ? `${md(s)} ${s.slice(11, 16)}` : "");

const th = { textAlign: "left", padding: "6px 8px", fontSize: 12, color: color.muted, borderBottom: `1px solid ${color.border}` } as const;
const td = { padding: "4px 8px", fontSize: 13, borderBottom: `1px solid ${color.border}`, verticalAlign: "top" } as const;

export function SourcePanel({ runId, reload, steps }: { runId: number; reload: number; steps?: ReactNode }) {
  const [sources, setSources] = useState<SourceStatus[]>([]);
  const [items, setItems] = useState<ItemRow[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getSourceStatus(runId), getItems(runId)])
      .then(([s, i]) => {
        setSources(s);
        setItems(i);
        setErr(null);
      })
      .catch((e: unknown) => setErr(e instanceof Error ? e.message : String(e)));
  }, [runId, reload]);

  const labelOf = (r: ItemRow): Label | null => r.selection?.final_label ?? r.selection?.ai_label ?? null;
  const count = (l: Label) => items.filter((r) => labelOf(r) === l).length;
  const sorted = [...items].sort((a, b) => (ORDER[labelOf(a) ?? "irrelevant"] ?? 3) - (ORDER[labelOf(b) ?? "irrelevant"] ?? 3));
  const nameOf = Object.fromEntries(sources.map((s) => [s.source, s.name]));

  if (err) return <p style={{ color: color.danger, fontSize: 13 }}>불러온 자료를 읽지 못했어요: {err}</p>;
  return (
    <div style={{ marginTop: 12 }}>
      <div style={{ display: "flex", gap: 24, alignItems: "flex-start", flexWrap: "wrap" }}>
      {steps && <div style={{ flex: "1 1 360px", minWidth: 0 }}>{steps}</div>}
      <div style={{ flex: "1 1 420px", minWidth: 0 }}>
      <h3 style={{ fontSize: 15, margin: "14px 0 6px" }}>출처별 수집 현황</h3>
      <table style={{ width: "100%", borderCollapse: "collapse" }}>
        <thead>
          <tr>
            <th style={th}>출처</th>
            <th style={th}>상태</th>
            <th style={th}>건수</th>
            <th style={th}>수집 시각</th>
          </tr>
        </thead>
        <tbody>
          {sources.map((s) => (
            <tr key={s.source}>
              <td style={td}>{s.name}</td>
              <td style={td}><Badge tone={STATUS[s.status].tone}>{STATUS[s.status].word}</Badge></td>
              <td style={td}>{s.count}건</td>
              <td style={td}>{hm(s.at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      </div>

      <details style={{ marginTop: 10 }}>
        <summary style={{ cursor: "pointer", fontWeight: 700, fontSize: 15 }}>
          가져온 자료 {items.length}건 · 관련 {count("relevant")} · 검토 필요 {count("review_needed")} · 무관 {count("irrelevant")}
        </summary>
        <div style={{ maxHeight: 360, overflow: "auto", marginTop: 6 }}>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr>
                <th style={th}>판정</th>
                <th style={th}>출처</th>
                <th style={th}>게시일</th>
                <th style={th}>제목</th>
                <th style={th}>사유</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((r) => {
                const l = labelOf(r);
                const byAi = r.selection !== null && r.selection.final_label === null;
                return (
                  <tr key={r.raw.id}>
                    <td style={td}>
                      {l ? <Badge tone={LABEL[l].tone}>{LABEL[l].word}</Badge> : "—"}
                      {byAi && <div style={{ marginTop: 4 }}><AiBadge /></div>}
                    </td>
                    <td style={{ ...td, whiteSpace: "nowrap" }}>{nameOf[r.raw.source] ?? r.raw.source}</td>
                    <td style={{ ...td, whiteSpace: "nowrap" }}>{md(r.raw.posted_at)}</td>
                    <td style={td}>
                      {r.raw.url ? <a href={r.raw.url} target="_blank" rel="noreferrer">{r.raw.title}</a> : r.raw.title}
                    </td>
                    <td style={{ ...td, color: color.muted, fontSize: 12 }}>{r.selection?.ai_reason ?? ""}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
