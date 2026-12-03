"use client";
// B1-15 고객사 키워드 (LSH). 위: 화주 · 품목 입력(이 PC에 저장). 아래: 전체 키워드 보기(드라이브·샘플은 읽기 전용).
import { useCallback, useEffect, useState } from "react";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { Loading } from "../../../components/ui/Loading";
import { type Column, Table } from "../../../components/ui/Table";
import { color } from "../../../components/ui/tokens";
import { getCustomers, getManualCustomers } from "../../../lib/api/b1/settings";
import type { CustomerSetting } from "../../../lib/types/b1";
import { ManualCustomers } from "./ManualCustomers";

type Kw = CustomerSetting["keywords"][number];

export function CustomerKeywords() {
  const [rows, setRows] = useState<CustomerSetting[] | null>(null);
  const [manual, setManual] = useState<CustomerSetting[]>([]);
  const [pick, setPick] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    getCustomers()
      .then((r) => { setRows(r); setPick((p) => (r.some((c) => c.customer_id === p) ? p : r[0]?.customer_id ?? "")); })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "오류"));
    getManualCustomers()
      .then(setManual)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "오류"));
  }, []);

  useEffect(load, [load]);

  if (error) return <ErrorState message={error} />;
  if (!rows) return <Loading />;
  const c = rows.find((r) => r.customer_id === pick) ?? rows[0];
  const columns: Column<Kw>[] = [
    { key: "o", header: "원산지", render: (k) => k.origin_country ?? "전 국가" },
    { key: "f", header: "식품유형", render: (k) => k.food_type },
    { key: "g", header: "상위 품목", render: (k) => k.group ?? "—" },
  ];
  return (
    <>
      <ManualCustomers rows={manual} contracted={rows.filter((r) => !r.manual)} onChange={load} />
      <h2 style={{ fontSize: 17 }}>전체 고객사 키워드</h2>
      {!c ? (
        <EmptyState message="고객사 설정이 없습니다. 위에서 화주와 품목을 입력하거나, 구글 드라이브 고객사 폴더를 연결해 주세요." />
      ) : (
        <>
          고객사:{" "}
          <select value={c.customer_id} onChange={(e) => setPick(e.target.value)}>
            {rows.map((r) => <option key={r.customer_id} value={r.customer_id}>{r.virtual ? "[가상] " : ""}{r.display_name}{r.persona ? ` · ${r.persona}` : ""} ({r.customer_id}){r.manual ? " · 화면 입력" : ""}</option>)}
          </select>
          <div style={{ marginTop: 8 }}><Table columns={columns} rows={c.keywords} rowKey={(k) => `${k.origin_country}-${k.food_type}`} /></div>
          {!c.manual && <p>제조사: {c.makers.join(", ") || "—"} · HS 코드: {c.hs_codes.join(", ") || "—"}</p>}
          <p style={{ color: color.muted }}>{c.manual ? "화면에서 입력한 화주 (위에서 고치기)" : "읽기 전용 (원본은 구글 드라이브)"}</p>
        </>
      )}
    </>
  );
}
