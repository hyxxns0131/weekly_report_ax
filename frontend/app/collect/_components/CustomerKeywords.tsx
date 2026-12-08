"use client";
// B1-15 고객사 키워드 (LSH). 12-03 설정 탭 → 자료 선별 탭(① 수집·분석 아래)으로 옮김.
// 두 칸: 🏢 보고서용 고객사 등록(드라이브 저장) · 📋 전체 고객사 키워드(읽기 전용).
// folded=false(팝업)면 두 칸을 접지 않고 한 번에 보인다.
// 기능·화면은 설정 탭에 있던 그대로다.
import { type ReactNode, useCallback, useEffect, useState } from "react";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { Loading } from "../../../components/ui/Loading";
import { type Column, Table } from "../../../components/ui/Table";
import { color, space } from "../../../components/ui/tokens";
import { getCustomers, getManualCustomers } from "../../../lib/api/b1/settings";
import type { CustomerSetting } from "../../../lib/types/b1";
import { ManualCustomers } from "./ManualCustomers";
import { customerLabel } from "./customerLabel";

type Kw = CustomerSetting["keywords"][number];

const TEXT = {
  manual: "🏢 보고서용 고객사 등록",
  manualHint: (n: number) => `화면에서 등록한 고객사 ${n}곳`,
  all: "📋 전체 고객사 키워드",
  allHint: (n: number) => `고객사 ${n}곳 · 매칭에 쓰는 원산지·식품유형`,
  tabManual: "등록/수정",
  tabAll: "전체 키워드",
  manualNote: "화면에서 입력한 화주 ([등록/수정] 탭에서 수정·삭제)",
  driveNote: "읽기 전용 (원본은 구글 드라이브)",
  empty: "고객사 설정이 없습니다. 위에서 화주와 품목을 입력하거나, 구글 드라이브 고객사 폴더를 연결해 주세요.",
};

function Fold({
  title,
  hint,
  open,
  onToggle,
  children,
  folded,
}: {
  title: string;
  hint: string;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
  folded: boolean;
}) {
  if (!folded) {
    return (
      <section style={{ background: color.card, border: `1px solid ${color.border}`, borderRadius: 12, padding: `${space.sm}px ${space.md}px` }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: space.sm, flexWrap: "wrap" }}>
          <span style={{ fontSize: 16, fontWeight: 700 }}>{title}</span>
          <small style={{ color: color.muted }}>{hint}</small>
        </div>
        <div style={{ marginTop: space.sm }}>{children}</div>
      </section>
    );
  }
  return (
    <section style={{ background: color.card, border: `1px solid ${color.border}`, borderRadius: 12, padding: `${space.sm}px ${space.md}px` }}>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        style={{ all: "unset", cursor: "pointer", display: "flex", alignItems: "baseline", gap: space.sm, width: "100%" }}
      >
        <span style={{ fontSize: 16, fontWeight: 700 }}>
          {open ? "▾" : "▸"} {title}
        </span>
        <small style={{ color: color.muted }}>{hint}</small>
        <small style={{ marginLeft: "auto", color: color.primary }}>{open ? "접기" : "펼치기"}</small>
      </button>
      {open && <div style={{ marginTop: space.sm }}>{children}</div>}
    </section>
  );
}

export function CustomerKeywords({ onChanged, folded = true }: { onChanged?: () => void; folded?: boolean }) {
  const [rows, setRows] = useState<CustomerSetting[] | null>(null);
  const [manual, setManual] = useState<CustomerSetting[]>([]);
  const [pick, setPick] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [openManual, setOpenManual] = useState(false);
  const [openAll, setOpenAll] = useState(false);
  const [tab, setTab] = useState<"manual" | "all">("manual");

  const load = useCallback(() => {
    getCustomers()
      .then((r) => { setRows(r); setPick((p) => (r.some((c) => c.customer_id === p) ? p : r[0]?.customer_id ?? "")); })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "오류"));
    getManualCustomers()
      .then(setManual)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "오류"));
  }, []);

  useEffect(load, [load]);

  // 등록을 바꾸면 아래 고객사별 요약 카드도 다시 읽는다
  const changed = useCallback(() => {
    load();
    onChanged?.();
  }, [load, onChanged]);

  if (error) return <ErrorState message={error} />;
  if (!rows) return <Loading />;
  const c = rows.find((r) => r.customer_id === pick) ?? rows[0];
  const columns: Column<Kw>[] = [
    { key: "o", header: "원산지", render: (k) => k.origin_country ?? "전 국가" },
    { key: "f", header: "식품유형", render: (k) => k.food_type },
    // 상위 품목은 화면에서 "주류(과실주, 위스키)"처럼 입력한 품목에만 있다. 없으면 칸을 숨긴다
    ...(c?.keywords.some((k) => k.group) ? [{ key: "g", header: "상위 품목", render: (k: Kw) => k.group ?? "—" }] : []),
  ];
  const manualBody = <ManualCustomers rows={manual} contracted={rows.filter((r) => !r.manual)} onChange={changed} bare />;
  const allBody = !c ? (
    <EmptyState message={TEXT.empty} />
  ) : (
    <>
      고객사:{" "}
      <select value={c.customer_id} onChange={(e) => setPick(e.target.value)}>
        {rows.map((r) => <option key={r.customer_id} value={r.customer_id}>{customerLabel(r)}</option>)}
      </select>
      <div style={{ marginTop: 8 }}><Table columns={columns} rows={c.keywords} rowKey={(k) => `${k.origin_country}-${k.food_type}`} /></div>
      {!c.manual && <p>제조사: {c.makers.join(", ") || "—"} · HS 코드: {c.hs_codes.join(", ") || "—"}</p>}
      <p style={{ color: color.muted }}>{c.manual ? TEXT.manualNote : TEXT.driveNote}</p>
    </>
  );
  // 팝업(🏢 고객사 관리)은 두 칸을 쌓지 않고 탭으로 나눈다 (12-08 A5)
  if (!folded) {
    const tabs = [
      { id: "manual" as const, label: TEXT.tabManual, hint: TEXT.manualHint(manual.length) },
      { id: "all" as const, label: TEXT.tabAll, hint: TEXT.allHint(rows.length) },
    ];
    const now = tabs.find((t) => t.id === tab) ?? tabs[0];
    return (
      <div>
        <div role="tablist" style={{ display: "flex", gap: space.xs, borderBottom: `1px solid ${color.border}`, marginBottom: space.sm }}>
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={t.id === now.id}
              onClick={() => setTab(t.id)}
              style={{
                all: "unset",
                cursor: "pointer",
                padding: `${space.xs}px ${space.md}px`,
                fontWeight: t.id === now.id ? 700 : 400,
                color: t.id === now.id ? color.primary : color.muted,
                borderBottom: `2px solid ${t.id === now.id ? color.primary : "transparent"}`,
                marginBottom: -1,
              }}
            >
              {t.label}
            </button>
          ))}
          <small style={{ marginLeft: "auto", alignSelf: "center", color: color.muted }}>{now.hint}</small>
        </div>
        {now.id === "manual" ? manualBody : allBody}
      </div>
    );
  }
  return (
    <div style={{ display: "grid", gap: space.sm, marginTop: space.lg }}>
      <Fold title={TEXT.manual} hint={TEXT.manualHint(manual.length)} open={openManual} onToggle={() => setOpenManual((v) => !v)} folded={folded}>
        {manualBody}
      </Fold>
      <Fold title={TEXT.all} hint={TEXT.allHint(rows.length)} open={openAll} onToggle={() => setOpenAll((v) => !v)} folded={folded}>
        {allBody}
      </Fold>
    </div>
  );
}
