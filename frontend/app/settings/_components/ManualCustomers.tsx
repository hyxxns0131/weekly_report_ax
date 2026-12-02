"use client";
// B1-15 화주 + 품목 입력 (LSH, 2026-12 기업 피드백). 저장은 이 PC의 data/ 파일에만 된다.
import { useState } from "react";
import { type Column, Table } from "../../../components/ui/Table";
import { color } from "../../../components/ui/tokens";
import { addManualCustomer, deleteManualCustomer, updateManualCustomer } from "../../../lib/api/b1/settings";
import type { CustomerSetting } from "../../../lib/types/b1";

const TEXT = {
  title: "화주 · 품목 입력",
  help: "화주와 품목만 입력하면 품목으로 관련 고객사를 판단합니다. 하위 유형이 맞으면 관련, 상위 품목만 맞으면 검토 필요입니다.",
  format: "품목 형식: 상위(하위, 하위) 또는 단어 하나. 여러 품목은 줄을 바꾸거나 ; 로 나눕니다.",
  example: "예) 주류(과실주, 위스키)\n냉동새우",
  name: "화주",
  pick: "화주를 고르세요",
  newOne: "+ 새 화주 직접 입력",
  newName: "새 화주 이름",
  addedTo: "계약 고객사에 품목 추가",
  pickHelp: "계약 고객사를 고르면 품목이 그 고객사에 더해집니다(고객사 카드는 그대로 하나). 목록에 없으면 새 화주로 입력하세요.",
  products: "품목",
  parsed: "판단에 쓰는 유형",
  add: "추가",
  save: "저장",
  cancel: "취소",
  edit: "고치기",
  remove: "지우기",
  confirmRemove: "이 화주를 지울까요?",
  saved: "저장했습니다. 이번 주 판단에 반영하려면 수집·선별에서 분석을 다시 실행하세요.",
  local: "이 PC에만 저장됩니다 (서버 DB·GitHub에 올리지 않음).",
} as const;

type Row = CustomerSetting;
const NEW = "__new__";

function label(c: Row): string {
  return c.persona ? `${c.display_name} · ${c.persona}` : c.display_name;
}

function parsedText(r: Row): string {
  return r.keywords.map((k) => (k.group ? `${k.food_type} (상위: ${k.group})` : k.food_type)).join(", ");
}

export function ManualCustomers({ rows, contracted, onChange }: { rows: Row[]; contracted: Row[]; onChange: () => void }) {
  const [pick, setPick] = useState(""); // 계약 고객사 ID 또는 NEW
  const [name, setName] = useState("");
  const [products, setProducts] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reset = () => { setPick(""); setName(""); setProducts(""); setEditing(null); };
  const base = contracted.find((c) => c.customer_id === pick);
  const finalName = base ? base.display_name : pick === NEW ? name.trim() : "";

  const run = async (job: () => Promise<unknown>, done: string) => {
    setError(null);
    try {
      await job();
      setMsg(done);
      onChange();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "오류");
    }
  };

  const submit = () =>
    run(async () => {
      const body = { display_name: finalName, products, base_id: base ? base.customer_id : null };
      if (editing) await updateManualCustomer(editing, body);
      else await addManualCustomer(body);
      reset();
    }, TEXT.saved);

  const columns: Column<Row>[] = [
    { key: "id", header: "ID", render: (r) => r.customer_id },
    {
      key: "name",
      header: TEXT.name,
      render: (r) => (r.base_id ? <>{r.display_name} <small style={{ color: color.muted }}>({TEXT.addedTo})</small></> : r.display_name),
    },
    { key: "p", header: TEXT.products, render: (r) => <span style={{ whiteSpace: "pre-wrap" }}>{r.products}</span> },
    { key: "k", header: TEXT.parsed, render: parsedText },
    {
      key: "act",
      header: "",
      render: (r) => (
        <>
          <button type="button" onClick={() => { setEditing(r.customer_id); setPick(r.base_id && contracted.some((c) => c.customer_id === r.base_id) ? r.base_id : NEW); setName(r.display_name); setProducts(r.products); }}>{TEXT.edit}</button>{" "}
          <button
            type="button"
            onClick={() => { if (window.confirm(TEXT.confirmRemove)) void run(() => deleteManualCustomer(r.customer_id), TEXT.saved); }}
          >
            {TEXT.remove}
          </button>
        </>
      ),
    },
  ];

  return (
    <section style={{ marginBottom: 24 }}>
      <h2 style={{ fontSize: 17 }}>{TEXT.title}</h2>
      <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.help}</p>
      <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.format}</p>
      <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.pickHelp}</p>
      <div style={{ display: "flex", gap: 8, alignItems: "flex-start", flexWrap: "wrap", margin: "8px 0" }}>
        <label>
          {TEXT.name}
          <br />
          <select value={pick} onChange={(e) => setPick(e.target.value)} style={{ width: 300 }}>
            <option value="">{TEXT.pick}</option>
            {contracted.map((c) => <option key={c.customer_id} value={c.customer_id}>{label(c)}</option>)}
            <option value={NEW}>{TEXT.newOne}</option>
          </select>
          {pick === NEW && (
            <>
              <br />
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder={TEXT.newName} style={{ width: 300, marginTop: 4 }} />
            </>
          )}
        </label>
        <label>
          {TEXT.products}
          <br />
          <textarea value={products} onChange={(e) => setProducts(e.target.value)} placeholder={TEXT.example} rows={3} style={{ width: 320 }} />
        </label>
        <div style={{ alignSelf: "flex-end" }}>
          <button type="button" className="primary" onClick={() => void submit()} disabled={!finalName || !products.trim()}>
            {editing ? TEXT.save : TEXT.add}
          </button>{" "}
          {editing && <button type="button" onClick={reset}>{TEXT.cancel}</button>}
        </div>
      </div>
      {error && <p style={{ color: color.danger }}>{error}</p>}
      {msg && !error && <p style={{ color: color.muted }}>{msg}</p>}
      {rows.length > 0 && <Table columns={columns} rows={rows} rowKey={(r) => r.customer_id} />}
      <p style={{ color: color.muted }}>{TEXT.local}</p>
    </section>
  );
}
