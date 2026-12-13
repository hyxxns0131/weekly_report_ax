"use client";
// AI 교차검증 결과 칸 (LSH, /collect · 12-12).
// 규칙이 확정 못 한 정보(△·✖)를 OpenAI와 Claude가 따로 보고, 다르면 한 번 다시 물은 결과를 보여 준다.
// 평소에는 한 줄 요약 + [AI 교차검증 ▾]만 보이고, 누르면 정보마다 두 AI 답을 나란히 본다(출처 ▾처럼).
// 저장된 기록(GET /cross-check)만 읽는다. 여기서 AI를 부르지 않는다.
import { useEffect, useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { getCrossCheck } from "../../../lib/api/b1/match";
import type { CrossCheckLog, CrossCheckRecord, CrossCheckVerdict, OneClickData } from "../../../lib/types/b1";

const TEXT = {
  open: "AI 교차검증 ▾",
  close: "AI 교차검증 ▴",
  off: (why: string) => `ⓘ AI 교차검증 꺼짐 · ${why}`,
  none: "ⓘ AI 교차검증: 이번 주에 AI가 다시 본 정보가 없어요",
  summary: (n: number, split: number, related: number, failed: number) =>
    `🤖 AI 교차검증 ${n}건 · 새 후보·갈림 ${related + split}곳${failed ? ` · 확인 못 함 ${failed}건` : ""}`,
  help: "규칙이 확정하지 못한 정보를 두 AI가 따로 봤어요. 둘 다 관련이거나 의견이 갈리면 '검토 필요' 후보, 둘 다 무관이면 무관으로 내렸어요. 확정(✔)과 담당자가 고친 값은 건드리지 않아요.",
  reasked: "재질문",
  customer: "고객사",
  result: "결과",
  openai: "OpenAI",
  claude: "Claude",
  yes: "관련",
  no: "무관",
  unknown: "답 없음",
  verdict: {
    agree_related: "두 AI 관련 → 후보",
    agree_unrelated: "두 AI 무관",
    split: "의견 갈림 → 후보",
    failed: "확인 못 함",
  },
  target: {
    agree_target: "수입식품 소식 맞음",
    agree_not_target: "수입식품 소식 아님",
    split: "소식 여부 의견 갈림",
    failed: "소식 여부 확인 못 함",
    "": "",
  },
  onlyNotable: "후보·갈림만 보기",
  all: "모두 보기",
  unrelatedN: (n: number) => `두 AI 무관 ${n}곳`,
};

const TONE: Record<CrossCheckVerdict["verdict"], string> = {
  agree_related: color.warning,
  split: color.warning,
  agree_unrelated: color.muted,
  failed: color.danger,
};

const notable = (v: CrossCheckVerdict) => v.verdict === "agree_related" || v.verdict === "split" || v.verdict === "failed";

function count(records: CrossCheckRecord[]) {
  const all = records.flatMap((r) => r.result.customers);
  return {
    related: all.filter((v) => v.verdict === "agree_related").length,
    split: all.filter((v) => v.verdict === "split").length,
    failed: records.filter((r) => r.result.target === "failed").length,
  };
}

function Answer({ related, reason }: { related: boolean | null; reason: string }) {
  const word = related === null ? TEXT.unknown : related ? TEXT.yes : TEXT.no;
  return (
    <td style={{ padding: "2px 6px", verticalAlign: "top" }}>
      <strong style={{ color: related ? color.warning : color.muted }}>{word}</strong>
      {reason && <small style={{ display: "block", color: color.muted }}>{reason}</small>}
    </td>
  );
}

function ItemBlock({ rec, title, nameOf, all }: { rec: CrossCheckRecord; title: string; nameOf: (id: string) => string; all: boolean }) {
  const rows = all ? rec.result.customers : rec.result.customers.filter(notable);
  const hidden = rec.result.customers.length - rows.length;
  const hot = rec.result.customers.some(notable);
  return (
    <details open={hot && rec.result.customers.filter(notable).length <= 3} style={{ borderTop: `1px solid ${color.border}`, padding: `${space.xs}px 0` }}>
      <summary style={{ cursor: "pointer", fontSize: 13 }}>
        <strong>{title}</strong>
        <small style={{ color: color.muted }}>
          {" "}
          · {TEXT.target[rec.result.target]}
          {rec.result.reasked && ` · ${TEXT.reasked}`}
        </small>
        {rec.result.customers.filter(notable).length > 0 && (
          <small style={{ color: color.warning, fontWeight: 700 }}> · 후보 {rec.result.customers.filter(notable).length}곳</small>
        )}
      </summary>
      {rows.length > 0 && (
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12, marginTop: 4 }}>
          <thead>
            <tr style={{ color: color.muted, textAlign: "left" }}>
              <th style={{ padding: "2px 6px" }}>{TEXT.customer}</th>
              <th style={{ padding: "2px 6px" }}>{TEXT.result}</th>
              <th style={{ padding: "2px 6px" }}>{TEXT.openai}</th>
              <th style={{ padding: "2px 6px" }}>{TEXT.claude}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((v) => (
              <tr key={v.customer_id} style={{ borderTop: `1px solid ${color.border}` }}>
                <td style={{ padding: "2px 6px", verticalAlign: "top", whiteSpace: "nowrap" }}>{nameOf(v.customer_id)}</td>
                <td style={{ padding: "2px 6px", verticalAlign: "top", whiteSpace: "nowrap", color: TONE[v.verdict], fontWeight: 700 }}>
                  {TEXT.verdict[v.verdict]}
                </td>
                <Answer related={v.openai_related} reason={v.openai_reason} />
                <Answer related={v.claude_related} reason={v.claude_reason} />
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {hidden > 0 && <small style={{ color: color.muted }}>{TEXT.unrelatedN(hidden)}</small>}
      {rec.result.errors.length > 0 && <small style={{ display: "block", color: color.danger }}>{rec.result.errors.join(" · ")}</small>}
    </details>
  );
}

/** data가 바뀌면(수집·분석·고치기 뒤) 기록을 다시 읽는다. message: 방금 분석이 돌려준 한 줄 */
export function CrossCheckBox({ runId, data, message }: { runId: number; data: OneClickData; message: string }) {
  const [log, setLog] = useState<CrossCheckLog | null>(null);
  const [open, setOpen] = useState(false);
  const [all, setAll] = useState(false);

  useEffect(() => {
    let alive = true;
    getCrossCheck(runId)
      .then((l) => alive && setLog(l))
      .catch(() => alive && setLog(null));
    return () => {
      alive = false;
    };
  }, [runId, data]);

  if (!log) return null;
  const titles = new Map(data.items.map((r) => [r.raw.id, r.raw.title]));
  const names = new Map(data.customers.map((c) => [c.customer_id, c.display_name]));
  const nameOf = (id: string) => names.get(id) ?? id;
  // 지금 이번 주 항목에 있는 정보만 (지운 항목 기록은 뺀다). 후보가 있는 정보가 위로
  const records = Object.entries(log.records)
    .filter(([id]) => titles.has(id))
    .map(([id, rec]) => ({ id, rec }))
    .sort((a, b) => b.rec.result.customers.filter(notable).length - a.rec.result.customers.filter(notable).length);

  if (records.length === 0)
    return <small style={{ color: color.muted }}>{log.off_reason ? TEXT.off(log.off_reason) : message || TEXT.none}</small>;

  const n = count(records.map((r) => r.rec));
  return (
    <div style={{ display: "grid", gap: 4 }}>
      <div style={{ display: "flex", alignItems: "center", gap: space.xs }}>
        <small style={{ fontWeight: 700, color: n.related + n.split ? color.warning : color.success }}>
          {TEXT.summary(records.length, n.split, n.related, n.failed)}
        </small>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} style={{ marginLeft: "auto", fontSize: 12, padding: "2px 8px" }}>
          {open ? TEXT.close : TEXT.open}
        </button>
      </div>
      {open && (
        <div style={{ display: "grid", gap: 2, padding: space.sm, border: `1px solid ${color.border}`, borderRadius: 8, maxHeight: 420, overflowY: "auto" }}>
          <small style={{ color: color.muted }}>{TEXT.help}</small>
          {message && <small style={{ fontWeight: 700 }}>{message}</small>}
          {log.off_reason && <small style={{ color: color.muted }}>{TEXT.off(log.off_reason)}</small>}
          <div>
            <button type="button" onClick={() => setAll(!all)} style={{ fontSize: 12, padding: "2px 8px" }}>
              {all ? TEXT.onlyNotable : TEXT.all}
            </button>
          </div>
          {records.map(({ id, rec }) => (
            <ItemBlock key={id} rec={rec} title={titles.get(id) ?? id} nameOf={nameOf} all={all} />
          ))}
        </div>
      )}
    </div>
  );
}
