"use client";
// 🏢 고객사 관리 팝업 안 (LSH, /collect · 12-10 정리).
// 오른쪽 "고객사" 칸([+ 추가]·[수정] 키워드 표)과 겹치는 기능은 뺐다. 여기에는 그 칸에 없는 것만 둔다.
//   ① 드라이브 저장 상태 + [드라이브에 다시 올리기]
//   ② 해외 제조사 고치기 (같은 제조사 규칙, 1순위)
//   ③ 삭제: 직접 등록한 고객사 지우기 / 계약 고객사에 더한 것 모두 지우기(드라이브 원본으로)
// 계약 고객사의 드라이브 원본 제조사는 고치지 않는다(원본 파일은 그대로, 더한 것만 기록).
import { useCallback, useEffect, useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import {
  addManualCustomer,
  deleteManualCustomer,
  getManualCustomers,
  getManualStatus,
  syncManualCustomers,
  updateManualCustomer,
} from "../../../lib/api/b1/settings";
import type { CustomerSetting, CustomerStoreStatus, ManualCustomerInput } from "../../../lib/types/b1";
import { SearchBox, usePaged } from "./customerSearch";

const TEXT = {
  hint: "키워드는 오른쪽 고객사 칸의 [수정]에서 고칩니다. 여기서는 해외 제조사와 삭제만 합니다.",
  makers: "해외 제조사",
  base: "드라이브 원본",
  added: "더한 제조사",
  none: "없음",
  makersPh: "한 줄에 하나 (예: 가상 증류소 X)",
  makersTip: "넣으면 같은 제조사 소식을 바로 '관련'으로 잡습니다 (판단 규칙 1순위).",
  edit: "제조사 수정",
  save: "저장",
  cancel: "취소",
  remove: "삭제",
  undo: "더한 것 지우기",
  confirmRemove: (n: string) => `${n} 등록을 삭제할까요? 이번 주 판단에서도 빠집니다.`,
  confirmUndo: (n: string) =>
    `${n}에 더한 키워드·제조사·제외를 모두 지우고 드라이브 원본으로 돌아갈까요?`,
  saved: "✔ 저장했습니다. 이번 주 고객사 판단에 바로 반영됩니다.",
  kind: { contract: "계약", manual: "직접", virtual: "가상" },
  driveOk: (at: string | null) => `✔ 구글 드라이브에 저장됨${at ? ` (${at.replace("T", " ").slice(0, 16)})` : ""}`,
  pending: "△ 이 PC에만 저장됨 · 드라이브 저장 대기",
  localOnly: "ⓘ 드라이브 고객사 폴더가 설정되지 않아 이 PC에만 저장됩니다.",
  noFile: "ⓘ 직접 등록한 고객사가 없습니다 (첫 등록 때 드라이브에 파일이 만들어집니다).",
  retry: "드라이브에 다시 올리기",
};

const lines = (s: string) => s.split(/[,\n;]/).map((x) => x.trim()).filter(Boolean);

/** 저장 위치 한 줄: 드라이브 저장됨 / 이 PC에만(대기) + [다시 올리기] */
function StoreLine({ store, onRetry }: { store: CustomerStoreStatus | null; onRetry: () => void }) {
  if (!store) return null;
  if (store.where === "local") return <small style={{ color: color.muted }}>{TEXT.localOnly}</small>;
  if (!store.pending && !store.synced_at) return <small style={{ color: color.muted }}>{TEXT.noFile}</small>;
  if (!store.pending) return <small style={{ color: color.success }}>{TEXT.driveOk(store.synced_at)}</small>;
  return (
    <div role="alert" style={{ display: "flex", gap: space.sm, alignItems: "center", flexWrap: "wrap", color: color.warning }}>
      <strong>{TEXT.pending}</strong>
      <small style={{ color: color.muted }}>{store.message}</small>
      <button type="button" onClick={onRetry} style={{ fontSize: 12 }}>
        {TEXT.retry}
      </button>
    </div>
  );
}

function Kind({ c }: { c: CustomerSetting }) {
  const [text, fg] = c.virtual ? [TEXT.kind.virtual, color.muted] : c.manual ? [TEXT.kind.manual, color.info] : [TEXT.kind.contract, color.success];
  return <small style={{ padding: "0 5px", borderRadius: 6, border: `1px solid ${fg}55`, color: fg, fontSize: 11, fontWeight: 700 }}>{text}</small>;
}

/** 등록 하나를 그대로 두고 제조사만 바꾼 저장 글 (excluded는 보내지 않으면 서버가 그대로 둔다) */
function withMakers(r: CustomerSetting, makers: string[]): ManualCustomerInput {
  return {
    display_name: r.display_name,
    products: r.products,
    base_id: r.base_id,
    domain: r.domain,
    food_types: r.food_types,
    origins: r.origins,
    makers,
    words: r.words,
  };
}

function Row({
  c,
  reg,
  run,
}: {
  c: CustomerSetting;
  reg: CustomerSetting | undefined; // 이 고객사의 화면 등록 (직접 등록이면 자기 자신, 계약이면 덧붙인 등록)
  run: (job: () => Promise<unknown>) => Promise<boolean>;
}) {
  const [open, setOpen] = useState(false);
  const mine = reg?.makers ?? [];
  const base = c.manual ? [] : c.makers.filter((m) => !mine.includes(m)); // 드라이브 원본 제조사 (못 고침)
  const [text, setText] = useState(mine.join("\n"));

  async function save() {
    const makers = lines(text);
    const ok = await run(() => {
      if (reg) return updateManualCustomer(reg.customer_id, withMakers(reg, makers));
      // 계약 고객사에 처음 더할 때: 그 고객사에 덧붙인 등록을 새로 만든다
      return addManualCustomer({
        display_name: c.display_name,
        products: "",
        base_id: c.customer_id,
        domain: null,
        food_types: [],
        origins: [],
        makers,
        words: [],
      });
    });
    if (ok) setOpen(false);
  }

  function remove() {
    if (!reg) return;
    const ask = c.manual ? TEXT.confirmRemove(c.display_name) : TEXT.confirmUndo(c.display_name);
    if (window.confirm(ask)) void run(() => deleteManualCustomer(reg.customer_id));
  }

  const all = [...base, ...mine];
  return (
    <div style={{ borderTop: `1px dashed ${color.border}`, padding: "8px 0", display: "grid", gap: 6 }}>
      <div style={{ display: "flex", gap: space.sm, alignItems: "center", flexWrap: "wrap" }}>
        <strong>{c.display_name}</strong>
        <Kind c={c} />
        <small style={{ flex: "1 1 200px", minWidth: 0, color: color.muted }}>
          🏭 {all.length ? all.join(", ") : TEXT.none}
        </small>
        <button type="button" onClick={() => { setText(mine.join("\n")); setOpen((v) => !v); }} style={{ fontSize: 12 }}>
          {open ? TEXT.cancel : TEXT.edit}
        </button>
        {reg && (
          <button type="button" onClick={remove} style={{ fontSize: 12, color: color.danger }}>
            {c.manual ? TEXT.remove : TEXT.undo}
          </button>
        )}
      </div>
      {open && (
        <div style={{ display: "grid", gap: 6, padding: space.sm, background: color.primarySoft, borderRadius: 8 }}>
          {base.length > 0 && (
            <small style={{ color: color.muted }}>
              {TEXT.base}: {base.join(", ")}
            </small>
          )}
          <label>
            <small>{base.length ? TEXT.added : TEXT.makers}</small>
            <textarea value={text} onChange={(e) => setText(e.target.value)} placeholder={TEXT.makersPh} rows={3} style={{ width: "100%", boxSizing: "border-box" }} />
          </label>
          <small style={{ color: color.muted }}>{TEXT.makersTip}</small>
          <div style={{ display: "flex", justifyContent: "flex-end" }}>
            <button type="button" className="primary" onClick={() => void save()}>
              {TEXT.save}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function CustomerManage({ customers, onChanged }: { customers: CustomerSetting[]; onChanged: () => void }) {
  const [regs, setRegs] = useState<CustomerSetting[]>([]); // 화면 등록 (직접 등록 + 계약 고객사에 덧붙인 것)
  const [store, setStore] = useState<CustomerStoreStatus | null>(null);
  const [query, setQuery] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const paged = usePaged(customers, query);

  const load = useCallback(() => {
    getManualCustomers().then(setRegs).catch(() => setRegs([]));
    getManualStatus().then(setStore).catch(() => setStore(null));
  }, []);
  useEffect(load, [load, customers]);

  async function run(job: () => Promise<unknown>): Promise<boolean> {
    setErr("");
    setMsg("");
    try {
      await job();
      setMsg(TEXT.saved);
      onChanged(); // 고객사 다시 읽기 → 이번 주 다시 판단 (page.customersChanged)
      return true;
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "오류");
      return false;
    }
  }

  const regOf = (c: CustomerSetting) =>
    c.manual ? regs.find((r) => r.customer_id === c.customer_id) : regs.find((r) => r.base_id === c.customer_id);

  return (
    <div style={{ display: "grid", gap: space.sm, minWidth: 0 }}>
      <small style={{ color: color.muted }}>{TEXT.hint}</small>
      <StoreLine
        store={store}
        onRetry={() => void syncManualCustomers().then(setStore).then(onChanged).catch((e: unknown) => setErr(e instanceof Error ? e.message : "오류"))}
      />
      <SearchBox value={query} onChange={setQuery} />
      {err && (
        <small role="alert" style={{ color: color.danger, fontWeight: 700 }}>
          ✖ {err}
        </small>
      )}
      {msg && !err && <small style={{ color: color.success, fontWeight: 700 }}>{msg}</small>}
      <div>
        {paged.shown.map((c) => (
          <Row key={c.customer_id} c={c} reg={regOf(c)} run={run} />
        ))}
        {paged.pager}
      </div>
    </div>
  );
}
