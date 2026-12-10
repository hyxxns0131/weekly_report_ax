"use client";
// 고객사별 요약 (LSH, /collect · 12-03 카드 → 접기 + 고객사 드롭다운 + 한 줄 목록으로 바꿈).
// 고객사 하나를 고르면 그 고객사와 연결된 소식이 한 줄씩 나온다: [분류] 내용 · 근거 ··· 관련/검토 필요
//   관련 = 초록, 검토 필요 = 주황, 무관(담당자 제외 포함)은 보이지 않는다.
// 보기 전용. 고치기는 아래 ② 확인·수정 카드에서 한다.
import { useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import type { CustomerSetting } from "../../../lib/types/b1";
import type { Line, LineCustomer } from "./OneClickResult";
import { whyOf } from "./WhyLine";
import { customerLabel } from "./customerLabel";

const TEXT = {
  title: "👥 고객사별 요약",
  hint: (n: number) => `관련 소식이 있는 고객사 ${n}곳 · 보기 전용, 고치기는 이번 주 항목에서`,
  open: "펼치기",
  close: "접기",
  customer: "고객사",
  option: (name: string, sure: number, maybe: number) => `${name} — 관련 ${sure} · 검토 필요 ${maybe}`,
  none: "이 고객사와 연결된 소식이 없습니다.",
  noCustomers: "고객사 설정이 없습니다. 위 🏢 보고서용 고객사 등록에서 추가하세요.",
  notReady: "① 수집·분석을 실행하면 고객사별로 정리됩니다.",
  sure: "관련",
  maybe: "검토 필요",
  link: "원문 ↗",
};

type Row = { line: Line; lc: LineCustomer };

function rowsOf(lines: Line[], customerId: string): Row[] {
  const out: Row[] = [];
  for (const line of lines) {
    const label = line.item?.selection ? (line.item.selection.final_label ?? line.item.selection.ai_label) : null;
    if (label === "irrelevant") continue;
    const lc = line.customers.find((x) => x.id === customerId);
    if (lc) out.push({ line, lc });
  }
  // 관련 먼저, 그다음 검토 필요
  return out.sort((a, b) => Number(b.lc.sure) - Number(a.lc.sure));
}

function Item({ row, customer }: { row: Row; customer: CustomerSetting }) {
  const { line, lc } = row;
  const fg = lc.sure ? color.success : color.warning;
  const why = whyOf(line, lc, customer);
  const pair = [why.ours, why.theirs].filter(Boolean).join(" ↔ ");
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: space.sm,
        flexWrap: "wrap",
        padding: `${space.xs}px ${space.md}px`,
        background: `${fg}12`,
        border: `1px solid ${fg}55`,
        borderLeft: `4px solid ${fg}`,
        borderRadius: 8,
      }}
    >
      <span style={{ fontSize: 12, fontWeight: 700, color: color.info, border: `1px solid ${color.info}`, borderRadius: 4, padding: "0 5px" }}>
        {line.tag}
      </span>
      <strong style={{ flex: "2 1 240px", minWidth: 0, wordBreak: "break-word" }}>{line.text}</strong>
      <small style={{ flex: "3 1 260px", minWidth: 0, color: color.text, wordBreak: "break-word" }} title={lc.reason}>
        {why.icon} {why.label}
        {pair && <span style={{ color: color.muted }}> · {pair}</span>}
      </small>
      {line.url && (
        <a href={line.url} target="_blank" rel="noreferrer">
          <small>{TEXT.link}</small>
        </a>
      )}
      <small style={{ fontWeight: 700, color: fg, whiteSpace: "nowrap", marginLeft: "auto" }}>
        {lc.sure ? `✔ ${TEXT.sure}` : `△ ${TEXT.maybe}`}
      </small>
    </div>
  );
}

export type CustomerCount = { c: CustomerSetting; rows: Row[]; sure: number; maybe: number };

/** 고객사별 관련·검토 필요 건수. 관련 많은 고객사 → 검토 필요 많은 고객사 → 나머지 순 (카드 요약도 씀) */
export function countByCustomer(customers: CustomerSetting[], lines: Line[]): CustomerCount[] {
  return customers
    .map((c) => {
      const rows = rowsOf(lines, c.customer_id);
      return { c, rows, sure: rows.filter((r) => r.lc.sure).length, maybe: rows.filter((r) => !r.lc.sure).length };
    })
    .sort((a, b) => b.sure - a.sure || b.maybe - a.maybe);
}

export function CustomerSummary({
  customers,
  lines,
  ready,
  bare = false,
  initial = "",
}: {
  customers: CustomerSetting[];
  lines: Line[];
  ready: boolean;
  bare?: boolean; // 팝업 안: 접기 머리 없이 바로 보인다
  initial?: string; // 처음 고를 고객사 ID (12-10: 우리 고객사 목록에서 누른 고객사)
}) {
  const [opened, setOpen] = useState(false);
  const open = bare || opened;
  const [pick, setPick] = useState(initial);
  const counted = countByCustomer(customers, lines);
  const withNews = counted.filter((x) => x.rows.length > 0).length;
  const current = counted.find((x) => x.c.customer_id === pick) ?? counted[0];

  return (
    <section
      style={bare ? undefined : {
        marginTop: space.lg,
        background: color.card,
        border: `1px solid ${color.border}`,
        borderRadius: 12,
        padding: `${space.sm}px ${space.md}px`,
      }}
    >
      {!bare && <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        style={{ all: "unset", cursor: "pointer", display: "flex", alignItems: "baseline", gap: space.sm, width: "100%" }}
      >
        <span style={{ fontSize: 16, fontWeight: 700 }}>
          {open ? "▾" : "▸"} {TEXT.title}
        </span>
        <small style={{ color: color.muted }}>{TEXT.hint(withNews)}</small>
        <small style={{ marginLeft: "auto", color: color.primary }}>{open ? TEXT.close : TEXT.open}</small>
      </button>}

      {open && (
        <div style={{ marginTop: bare ? 0 : space.sm, display: "grid", gap: space.sm }}>
          {!ready ? (
            <small style={{ color: color.muted }}>{TEXT.notReady}</small>
          ) : !current ? (
            <small style={{ color: color.muted }}>{TEXT.noCustomers}</small>
          ) : (
            <>
              <label style={{ display: "flex", alignItems: "center", gap: space.sm, flexWrap: "wrap" }}>
                {TEXT.customer}
                <select value={current.c.customer_id} onChange={(e) => setPick(e.target.value)} style={{ maxWidth: "100%" }}>
                  {counted.map(({ c, sure, maybe }) => (
                    <option key={c.customer_id} value={c.customer_id}>
                      {TEXT.option(customerLabel(c), sure, maybe)}
                    </option>
                  ))}
                </select>
              </label>
              {current.rows.length === 0 ? (
                <small style={{ color: color.muted }}>{TEXT.none}</small>
              ) : (
                current.rows.map((r) => <Item key={r.line.key} row={r} customer={current.c} />)
              )}
            </>
          )}
        </div>
      )}
    </section>
  );
}
