"use client";
// B1-15 보고서용 고객사 등록 (LSH, 2026-12 기업 피드백·12-02 미팅).
// 기준 저장소는 구글 드라이브 고객사 폴더의 등록 파일, 이 PC에는 사본. 드라이브에 못 올리면 "저장 대기".
// 기구·용기 신고 관리(검역 이력) 데이터와는 따로 저장한다.
import { useCallback, useEffect, useState } from "react";
import { type Column, Table } from "../../../components/ui/Table";
import { color } from "../../../components/ui/tokens";
import {
  addManualCustomer,
  deleteManualCustomer,
  getManualStatus,
  syncManualCustomers,
  updateManualCustomer,
} from "../../../lib/api/b1/settings";
import type { CustomerDomain, CustomerSetting, CustomerStoreStatus, ManualCustomerInput } from "../../../lib/types/b1";

const TEXT = {
  title: "보고서용 고객사 등록",
  help: "고객사를 고르고 키워드를 더하면, 제품명·식품유형·본문에 그 단어가 나오는 공지를 그 고객사에 '검토 필요'로 연결합니다. 기구·용기 신고 관리 데이터와는 따로 저장합니다.",
  format: "품목 형식: 상위(하위, 하위) 또는 단어 하나. 여러 개는 줄을 바꾸거나 ; 로 나눕니다. 그 밖의 칸은 쉼표로 나눕니다.",
  example: "예) 주류(과실주, 위스키)\n전분",
  name: "고객사(화주)",
  pick: "고객사를 고르세요",
  newOne: "+ 새 고객사 직접 입력",
  newName: "새 고객사 이름",
  addedTo: "계약 고객사에 추가",
  pickHelp: "계약 고객사를 고르면 입력이 그 고객사에 더해집니다(고객사 카드는 그대로 하나). 목록에 없으면 새 고객사로 입력하세요.",
  domain: "분야",
  products: "취급 품목",
  foodTypes: "식품유형 (선택)",
  origins: "원산지 (선택, 비우면 전 국가)",
  makers: "해외 제조사 (선택)",
  words: "키워드 (쉼표로 여러 개)",
  more: "자세히 (품목·원산지·제조사)",
  less: "간단히",
  parsed: "판단에 쓰는 유형",
  add: "등록",
  save: "저장",
  cancel: "취소",
  edit: "고치기",
  remove: "지우기",
  confirmRemove: "이 고객사 등록을 지울까요?",
  saved: "저장했습니다. 이번 주 판단에 반영하려면 수집·선별에서 분석을 다시 실행하세요.",
  need: "품목·식품유형·해외 제조사 중 하나는 입력해 주세요.",
  driveOk: (at: string | null) => `구글 드라이브에 저장됨${at ? ` (${at.replace("T", " ")})` : ""}`,
  pending: "이 PC에만 저장됨 · 드라이브 저장 대기",
  localOnly: "드라이브 고객사 폴더가 설정되지 않아 이 PC에만 저장됩니다.",
  retry: "드라이브에 다시 올리기",
  noFile: "구글 드라이브 고객사 폴더에 저장합니다. 아직 등록한 고객사가 없습니다 (첫 등록 때 파일이 만들어집니다).",
  file: (name: string) => `드라이브 고객사 폴더 / ${name}`,
} as const;

const DOMAINS: { value: CustomerDomain; label: string }[] = [
  { value: "food", label: "식품(가공식품)" },
  { value: "agri", label: "농·임·수·축산물" },
  { value: "additive", label: "식품첨가물" },
  { value: "container", label: "기구·용기·포장" },
];

type Row = CustomerSetting;
type Form = { pick: string; name: string; domain: CustomerDomain | ""; products: string; foodTypes: string; origins: string; makers: string; words: string };
const NEW = "__new__";
const EMPTY: Form = { pick: "", name: "", domain: "", products: "", foodTypes: "", origins: "", makers: "", words: "" };

function label(c: Row): string {
  const name = c.virtual ? `[가상] ${c.display_name}` : c.display_name;
  return c.persona ? `${name} · ${c.persona}` : name;
}

function parsedText(r: Row): string {
  return r.keywords
    .map((k) => `${k.origin_country ? `${k.origin_country} ` : ""}${k.food_type}${k.group ? ` (상위: ${k.group})` : ""}`)
    .join(", ");
}

const list = (s: string) => s.split(/[,\n;]/).map((x) => x.trim()).filter(Boolean);
const domainLabel = (d: CustomerDomain | null) => DOMAINS.find((x) => x.value === d)?.label ?? "";

export function ManualCustomers({ rows, contracted, onChange }: { rows: Row[]; contracted: Row[]; onChange: () => void }) {
  const [form, setForm] = useState<Form>(EMPTY);
  const [editing, setEditing] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [store, setStore] = useState<CustomerStoreStatus | null>(null);
  const [more, setMore] = useState(false); // 품목·식품유형·원산지·제조사·분야 (기본은 키워드만)

  const loadStatus = useCallback(() => {
    getManualStatus().then(setStore).catch(() => setStore(null));
  }, []);
  useEffect(loadStatus, [loadStatus, rows]);

  const set = (k: keyof Form) => (v: string) => setForm((f) => ({ ...f, [k]: v }));
  const reset = () => { setForm(EMPTY); setEditing(null); };
  const base = contracted.find((c) => c.customer_id === form.pick);
  const finalName = base ? base.display_name : form.pick === NEW ? form.name.trim() : "";
  const hasData = Boolean(form.products.trim() || list(form.foodTypes).length || list(form.makers).length);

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
      const body: ManualCustomerInput = {
        display_name: finalName,
        products: form.products,
        base_id: base ? base.customer_id : null,
        domain: form.domain || null,
        food_types: list(form.foodTypes),
        origins: list(form.origins),
        makers: list(form.makers),
        words: list(form.words),
      };
      if (editing) await updateManualCustomer(editing, body);
      else await addManualCustomer(body);
      reset();
    }, TEXT.saved);

  const startEdit = (r: Row) => {
    setEditing(r.customer_id);
    setMore(Boolean(r.domain || r.products || r.food_types.length || r.origins.length || r.makers.length));
    setForm({
      pick: r.base_id && contracted.some((c) => c.customer_id === r.base_id) ? r.base_id : NEW,
      name: r.display_name,
      domain: r.domain ?? "",
      products: r.products,
      foodTypes: r.food_types.join(", "),
      origins: r.origins.join(", "),
      makers: r.makers.join("\n"),
      words: r.words.join(", "),
    });
  };

  const columns: Column<Row>[] = [
    { key: "id", header: "ID", render: (r) => r.customer_id },
    {
      key: "name",
      header: TEXT.name,
      render: (r) => (r.base_id ? <>{r.display_name} <small style={{ color: color.muted }}>({TEXT.addedTo})</small></> : r.display_name),
    },
    { key: "d", header: TEXT.domain, render: (r) => domainLabel(r.domain) },
    { key: "p", header: TEXT.products, render: (r) => <span style={{ whiteSpace: "pre-wrap" }}>{[r.products, ...r.food_types].filter(Boolean).join("\n")}</span> },
    { key: "k", header: TEXT.parsed, render: parsedText },
    { key: "m", header: TEXT.makers, render: (r) => r.makers.join(", ") },
    { key: "w", header: TEXT.words, render: (r) => r.words.join(", ") },
    {
      key: "act",
      header: "",
      render: (r) => (
        <>
          <button type="button" onClick={() => startEdit(r)}>{TEXT.edit}</button>{" "}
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

  const field = (title: string, k: keyof Form, placeholder = "", rowsN = 1) => (
    <label>
      {title}
      <br />
      {rowsN > 1 ? (
        <textarea value={form[k]} onChange={(e) => set(k)(e.target.value)} placeholder={placeholder} rows={rowsN} style={{ width: 260 }} />
      ) : (
        <input value={form[k]} onChange={(e) => set(k)(e.target.value)} placeholder={placeholder} style={{ width: 260 }} />
      )}
    </label>
  );

  return (
    <section style={{ marginBottom: 24 }}>
      <h2 style={{ fontSize: 17 }}>{TEXT.title}</h2>
      <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.help}</p>
      <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.format}</p>
      <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.pickHelp}</p>
      <StoreLine store={store} onRetry={() => void syncManualCustomers().then(setStore).then(onChange).catch((e: unknown) => setError(e instanceof Error ? e.message : "오류"))} />
      <div style={{ display: "flex", gap: 8, alignItems: "flex-start", flexWrap: "wrap", margin: "8px 0" }}>
        <label>
          {TEXT.name}
          <br />
          <select value={form.pick} onChange={(e) => set("pick")(e.target.value)} style={{ width: 260 }}>
            <option value="">{TEXT.pick}</option>
            {contracted.map((c) => <option key={c.customer_id} value={c.customer_id}>{label(c)}</option>)}
            <option value={NEW}>{TEXT.newOne}</option>
          </select>
          {form.pick === NEW && (
            <>
              <br />
              <input value={form.name} onChange={(e) => set("name")(e.target.value)} placeholder={TEXT.newName} style={{ width: 260, marginTop: 4 }} />
            </>
          )}
        </label>
        {field(TEXT.words, "words", "예) 전분, 옥수수")}
        {more && (
          <>
            <label>
              {TEXT.domain}
              <br />
              <select value={form.domain} onChange={(e) => set("domain")(e.target.value)} style={{ width: 180 }}>
                <option value="">-</option>
                {DOMAINS.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
              </select>
            </label>
            {field(TEXT.products, "products", TEXT.example, 3)}
            {field(TEXT.foodTypes, "foodTypes", "예) 전분, 변성전분")}
            {field(TEXT.origins, "origins", "예) 중국, 태국")}
            {field(TEXT.makers, "makers", "한 줄에 하나", 2)}
          </>
        )}
        <div style={{ alignSelf: "flex-end" }}>
          <button type="button" onClick={() => setMore((v) => !v)}>{more ? TEXT.less : TEXT.more}</button>{" "}
          <button type="button" className="primary" onClick={() => void submit()} disabled={!finalName || !hasData} title={hasData ? undefined : TEXT.need}>
            {editing ? TEXT.save : TEXT.add}
          </button>{" "}
          {editing && <button type="button" onClick={reset}>{TEXT.cancel}</button>}
        </div>
      </div>
      {error && <p style={{ color: color.danger }}>{error}</p>}
      {msg && !error && <p style={{ color: color.muted }}>{msg}</p>}
      {rows.length > 0 && <Table columns={columns} rows={rows} rowKey={(r) => r.customer_id} />}
    </section>
  );
}

/** 저장 위치 한 줄: 드라이브 저장됨 / 이 PC에만(대기) + [다시 올리기]. 키워드 팝업에서도 쓴다. */
export function StoreLine({ store, onRetry }: { store: CustomerStoreStatus | null; onRetry: () => void }) {
  if (!store) return null;
  if (store.where === "local") return <p style={{ color: color.muted, margin: "4px 0" }}>ⓘ {TEXT.localOnly}</p>;
  if (!store.pending && !store.synced_at) {
    return <p style={{ color: color.muted, margin: "4px 0" }}>ⓘ {TEXT.noFile}</p>;
  }
  if (!store.pending) {
    return (
      <p style={{ color: color.success, margin: "4px 0" }} title={TEXT.file(store.file_name)}>
        ✔ {TEXT.driveOk(store.synced_at)}
      </p>
    );
  }
  return (
    <p role="alert" style={{ color: color.warning, margin: "4px 0" }}>
      △ {TEXT.pending}
      <br />
      <small style={{ color: color.muted }}>{store.message}</small>{" "}
      <button type="button" onClick={onRetry}>{TEXT.retry}</button>
    </p>
  );
}
