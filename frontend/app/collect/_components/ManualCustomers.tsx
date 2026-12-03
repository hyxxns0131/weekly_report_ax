"use client";
// B1-15 보고서용 고객사 등록 (LSH, 2026-12 기업 피드백·12-02 미팅). 12-03 설정 탭 → 자료 선별 탭으로 옮김.
// 기준 저장소는 구글 드라이브 고객사 폴더의 등록 파일, 이 PC에는 사본. 드라이브에 못 올리면 "저장 대기".
// 기구·용기 신고 관리(검역 이력) 데이터와는 따로 저장한다.
import { useCallback, useEffect, useState } from "react";
import { type Column, Table } from "../../../components/ui/Table";
import { HelpTip } from "./HelpTip";
import { customerLabel } from "./customerLabel";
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
  contractedGroup: "계약 고객사 (입력이 이 고객사에 더해짐)",
  mineGroup: "직접 등록한 고객사 (고르면 고치기)",
  newName: "새 고객사 이름",
  addedTo: "계약 고객사에 추가",
  tipWords: "🔑 키워드: 제품명·식품유형·본문 어디든 이 단어가 나오면 그 고객사에 연결합니다. 원료명·상표처럼 식품유형이 아닌 말도 잡을 수 있지만, 넓게 잡는 만큼 항상 '검토 필요'로만 둡니다 (한 글자는 무시).",
  tipMakers: "🏭 해외 제조사: 꼭 넣어 주세요. 같은 제조사 소식은 가장 확실한 근거라 바로 '관련'이 됩니다. 한 줄에 하나, Co., Ltd. 같은 꼬리는 빼고 비교합니다.",
  tipMore: "[자세히]의 품목은 주류(과실주, 위스키)처럼 묶어 쓰면 그 아래 유형까지 잡습니다.",
  pickHelp: "계약 고객사를 고르면 입력이 그 고객사에 더해집니다(고객사 카드는 그대로 하나). 목록에 없으면 새 고객사로 입력하세요.",
  domain: "분야",
  products: "취급 품목",
  foodTypes: "식품유형 (선택)",
  origins: "원산지 (선택, 비우면 전 국가)",
  makers: "해외 제조사",
  words: "키워드 (쉼표로 여러 개)",
  wordsHint: "제품명·식품유형·본문 아무 데나 이 단어가 나오면 연결합니다 (예: 전분, 옥수수)",
  makersHint: "한 줄에 하나 (예: 가상 증류소 X)",
  more: "자세히 (분야·품목·식품유형·원산지)",
  less: "간단히",
  parsed: "판단에 쓰는 유형",
  add: "등록",
  save: "저장",
  cancel: "취소",
  edit: "고치기",
  remove: "지우기",
  confirmRemove: "이 고객사 등록을 지울까요?",
  saved: "저장했습니다. 이번 주 판단에 반영하려면 수집·선별에서 분석을 다시 실행하세요.",
  need: "해외 제조사·키워드·품목·식품유형 중 하나는 입력해 주세요.",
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
const EDIT = "__edit__:"; // 드롭다운에서 직접 등록한 고객사를 고르면 그 등록을 고친다
const EMPTY: Form = { pick: "", name: "", domain: "", products: "", foodTypes: "", origins: "", makers: "", words: "" };

function label(c: Row): string {
  return customerLabel(c);
}

function parsedText(r: Row): string {
  return r.keywords
    .map((k) => `${k.origin_country ? `${k.origin_country} ` : ""}${k.food_type}${k.group ? ` (상위: ${k.group})` : ""}`)
    .join(", ");
}

const list = (s: string) => s.split(/[,\n;]/).map((x) => x.trim()).filter(Boolean);
const domainLabel = (d: CustomerDomain | null) => DOMAINS.find((x) => x.value === d)?.label ?? "";

export function ManualCustomers({
  rows,
  contracted,
  onChange,
  bare = false,
}: {
  rows: Row[];
  contracted: Row[];
  onChange: () => void;
  bare?: boolean; // 접기 머리줄이 제목을 대신할 때 제목 줄을 숨긴다
}) {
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
  const hasData = Boolean(
    form.products.trim() || list(form.foodTypes).length || list(form.makers).length || list(form.words).length,
  );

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
      {!bare && <h2 style={{ fontSize: 17 }}>{TEXT.title}</h2>}
      <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
        <small style={{ color: color.muted }}>입력 방법</small>
        <HelpTip lines={[TEXT.tipWords, TEXT.tipMakers, TEXT.pickHelp, TEXT.tipMore]} />
      </div>
      <StoreLine store={store} onRetry={() => void syncManualCustomers().then(setStore).then(onChange).catch((e: unknown) => setError(e instanceof Error ? e.message : "오류"))} />
      <div style={{ display: "flex", gap: 8, alignItems: "flex-start", flexWrap: "wrap", margin: "8px 0" }}>
        <label>
          {TEXT.name}
          <br />
          <select
            value={editing && form.pick === NEW ? `${EDIT}${editing}` : form.pick}
            onChange={(e) => {
              const v = e.target.value;
              const mine = v.startsWith(EDIT) ? rows.find((r) => r.customer_id === v.slice(EDIT.length)) : undefined;
              if (mine) startEdit(mine);
              else set("pick")(v);
            }}
            style={{ width: 260 }}
          >
            <option value="">{TEXT.pick}</option>
            <optgroup label={TEXT.contractedGroup}>
              {contracted.map((c) => <option key={c.customer_id} value={c.customer_id}>{label(c)}</option>)}
            </optgroup>
            {/* 계약 고객사에 더한 등록은 위 계약 고객사로 보이므로, 새로 만든 고객사만 */}
            {rows.some((r) => !r.base_id) && (
              <optgroup label={TEXT.mineGroup}>
                {rows.filter((r) => !r.base_id).map((r) => (
                  <option key={r.customer_id} value={`${EDIT}${r.customer_id}`}>{label(r)}</option>
                ))}
              </optgroup>
            )}
            <option value={NEW}>{TEXT.newOne}</option>
          </select>
          {form.pick === NEW && (
            <>
              <br />
              <input value={form.name} onChange={(e) => set("name")(e.target.value)} placeholder={TEXT.newName} style={{ width: 260, marginTop: 4 }} />
            </>
          )}
        </label>
        {/* 입력 칸은 고객사를 고른 뒤에만 (계약 고객사 → 그 고객사에 더함, 새 고객사 → 새로 등록) */}
        {(form.pick !== "" || editing !== null) && (
          <>
            {field(TEXT.makers, "makers", TEXT.makersHint, 2)}
            <label>
              {TEXT.words}
              <br />
              <textarea
                value={form.words}
                onChange={(e) => set("words")(e.target.value)}
                placeholder={TEXT.wordsHint}
                rows={2}
                style={{ width: 300 }}
              />
            </label>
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
              </>
            )}
            <div style={{ alignSelf: "flex-end" }}>
              <button type="button" onClick={() => setMore((v) => !v)}>{more ? TEXT.less : TEXT.more}</button>{" "}
              <button type="button" className="primary" onClick={() => void submit()} disabled={!finalName || !hasData} title={hasData ? undefined : TEXT.need}>
                {editing ? TEXT.save : TEXT.add}
              </button>{" "}
              {editing && <button type="button" onClick={reset}>{TEXT.cancel}</button>}
            </div>
          </>
        )}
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
