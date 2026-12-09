"use client";
// B1-15 보고서용 고객사 등록 (LSH, 2026-12 기업 피드백·12-02 미팅). 12-03 설정 탭 → 자료 선별 탭으로 옮김.
// 기준 저장소는 구글 드라이브 고객사 폴더의 등록 파일, 이 PC에는 사본. 드라이브에 못 올리면 "저장 대기".
// 기구·용기 신고 관리(검역 이력) 데이터와는 따로 저장한다.
import { useCallback, useEffect, useState } from "react";
import { type Column, Table } from "../../../components/ui/Table";
import { HelpTip } from "./HelpTip";
import { customerLabel } from "./customerLabel";
import { usePaged } from "./customerSearch";
import { unknownCountries } from "./KeywordTableEdit";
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
  example: "예) 가상 로봇 완구\n폴리프로필렌, 장난감\n주류(과실주, 위스키)",
  name: "고객사(화주)",
  pick: "고객사를 고르세요",
  newOne: "+ 새 고객사 직접 입력",
  contractedGroup: "계약 고객사 (입력이 이 고객사에 더해짐)",
  mineGroup: "직접 등록한 고객사 (고르면 수정)",
  newName: "새 고객사 이름",
  addedTo: "계약 고객사에 추가",
  replaces: "원본 키워드 바꿈",
  replacesHint: "드라이브 원본 키워드에 더하거나 뺀 고객사입니다. 판단 키워드 = (원본 − 제외) + 추가. 이 등록을 삭제하면 원본 키워드로 돌아갑니다.",
  excludedNote: (t: string) => `판단에서 뺀 원본 키워드: ${t} · [전체 키워드] 탭 표에서 고칩니다`,
  tipWords: "🔑 키워드: 제품명·식품유형·재질 등. 쉼표·줄바꿈으로 여러 개 (예: 주류(과실주, 위스키)). 원산지가 줄마다 다르면 '영국: 위스키'처럼 줄 앞에. 전체 키워드 탭의 표와 같은 내용이라 어느 쪽에서 고쳐도 같이 바뀝니다. 계약 고객사는 원본 키워드에 더할 것만 적고, 원본 키워드를 빼려면 [전체 키워드] 탭 표에서 그 줄을 지우세요.",
  tipMakers: "🏭 해외 제조사: 선택. 넣으면 같은 제조사 소식을 바로 '관련'으로 잡아 더 정확해집니다.",
  pickHelp: "고객사를 고르면 그 고객사에 더해지고, 없으면 새 고객사로 입력합니다.",
  domain: "분야",
  origins: "원산지 (선택, 비우면 전 국가)",
  makers: "해외 제조사",
  words: "키워드 (제품명·재질·식품유형 등, 쉼표·줄바꿈으로 여러 개)",
  makersHint: "한 줄에 하나 (예: 가상 증류소 X)",
  more: "자세히 (분야·원산지)",
  less: "간단히",
  add: "등록",
  save: "저장",
  cancel: "취소",
  edit: "수정",
  remove: "삭제",
  confirmRemove: "이 고객사 등록을 삭제할까요?",
  confirmRemoveBase: "이 등록을 삭제하면 더한 키워드·제외가 모두 지워지고 드라이브 원본 키워드로 돌아갑니다. 삭제할까요?",
  saved: "✔ 저장했습니다. 이번 주 고객사 판단에 바로 반영됩니다.",
  need: "해외 제조사나 키워드를 하나 이상 입력해 주세요.",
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
type Form = { pick: string; name: string; domain: CustomerDomain | ""; origins: string; makers: string; words: string };
const NEW = "__new__";
const EDIT = "__edit__:"; // 드롭다운에서 직접 등록한 고객사를 고르면 그 등록을 고친다
const EMPTY: Form = { pick: "", name: "", domain: "", origins: "", makers: "", words: "" };

// 뺀 원본 키워드 한 줄 ("프랑스 과실주, 위스키")
const kwList = (ks: Row["excluded"]) => ks.map((k) => (k.origin_country ? `${k.origin_country} ${k.food_type}` : k.food_type)).join(", ");

function label(c: Row): string {
  return customerLabel(c);
}

// 12-07: 취급 품목·식품유형·키워드 칸을 키워드 하나로 합쳤다. 예전에 나눠 저장한 등록은 합쳐 보여 준다.
function keywordText(r: Row): string {
  return [r.products, ...r.food_types, ...r.words].map((x) => x.trim()).filter(Boolean).join("\n");
}

const list = (s: string) => s.split(/[,\n;]/).map((x) => x.trim()).filter(Boolean);
const domainLabel = (d: CustomerDomain | null) => DOMAINS.find((x) => x.value === d)?.label ?? "";

export function ManualCustomers({
  rows,
  contracted,
  onChange,
  bare = false,
  query = "",
}: {
  rows: Row[];
  contracted: Row[];
  onChange: () => void;
  bare?: boolean; // 접기 머리줄이 제목을 대신할 때 제목 줄을 숨긴다
  query?: string; // 12-09: 고객사 검색어 (아래 등록 표를 거른다. 비면 5곳씩 페이지)
}) {
  const paged = usePaged(rows, query);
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
  const hasData = Boolean(form.words.trim() || list(form.makers).length);
  const badOrigins = unknownCountries(error);
  const editingRow = editing ? rows.find((r) => r.customer_id === editing) : undefined;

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
        // 키워드 글은 통째로 products에 보낸다: 서버가 "주류(과실주, 위스키)" 묶음을 괄호째 나눈다
        products: form.words.trim(),
        base_id: base ? base.customer_id : null,
        domain: form.domain || null,
        food_types: [],
        origins: list(form.origins),
        makers: list(form.makers),
        words: [],
      };
      if (editing) await updateManualCustomer(editing, body);
      else await addManualCustomer(body);
      reset();
    }, TEXT.saved);

  const startEdit = (r: Row) => {
    setEditing(r.customer_id);
    setMore(Boolean(r.domain || r.origins.length));
    setForm({
      pick: r.base_id && contracted.some((c) => c.customer_id === r.base_id) ? r.base_id : NEW,
      name: r.display_name,
      domain: r.domain ?? "",
      origins: r.origins.join(", "),
      makers: r.makers.join("\n"),
      words: keywordText(r),
    });
  };

  const columns: Column<Row>[] = [
    { key: "id", header: "ID", render: (r) => r.customer_id },
    {
      key: "name",
      header: TEXT.name,
      render: (r) =>
        r.base_id ? (
          <>
            {r.display_name}{" "}
            <small style={{ color: r.keywords_edited ? color.warning : color.muted }} title={r.keywords_edited ? TEXT.replacesHint : undefined}>
              ({r.keywords_edited ? TEXT.replaces : TEXT.addedTo})
            </small>
          </>
        ) : (
          r.display_name
        ),
    },
    { key: "d", header: TEXT.domain, render: (r) => domainLabel(r.domain) },
    { key: "w", header: TEXT.words, render: (r) => <span style={{ whiteSpace: "pre-wrap" }}>{keywordText(r)}</span> },
    { key: "m", header: TEXT.makers, render: (r) => r.makers.join(", ") },
    {
      key: "act",
      header: "",
      render: (r) => (
        <>
          <button type="button" onClick={() => startEdit(r)}>{TEXT.edit}</button>{" "}
          <button
            type="button"
            onClick={() => { if (window.confirm(r.keywords_edited ? TEXT.confirmRemoveBase : TEXT.confirmRemove)) void run(() => deleteManualCustomer(r.customer_id), TEXT.saved); }}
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
        <HelpTip lines={[TEXT.tipWords, TEXT.tipMakers, TEXT.pickHelp]} />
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
              // 계약 고객사에 덧붙인 등록이 이미 있으면 새로 만들지 않고 그 등록을 고친다 (표와 같은 내용)
              const added = rows.find((r) => r.base_id === v);
              if (mine) startEdit(mine);
              else if (added) startEdit(added);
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
                placeholder={TEXT.example}
                rows={3}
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
                <label>
                  {TEXT.origins}
                  <br />
                  <input
                    value={form.origins}
                    onChange={(e) => set("origins")(e.target.value)}
                    placeholder="예) 중국, 태국 (모든 키워드에 붙음)"
                    aria-invalid={badOrigins.length > 0}
                    style={{ width: 260, ...(badOrigins.length ? { borderColor: color.danger, outlineColor: color.danger } : {}) }}
                  />
                </label>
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
      {editingRow && editingRow.excluded.length > 0 && (
        <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.excludedNote(kwList(editingRow.excluded))}</p>
      )}
      {error && <p role="alert" style={{ color: color.danger, fontWeight: 700 }}>✖ {error}</p>}
      {msg && !error && <p style={{ color: color.muted }}>{msg}</p>}
      {rows.length > 0 && (
        <>
          {paged.shown.length > 0 && <Table columns={columns} rows={paged.shown} rowKey={(r) => r.customer_id} />}
          {paged.pager}
        </>
      )}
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
