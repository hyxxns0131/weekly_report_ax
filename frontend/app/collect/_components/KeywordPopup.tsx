"use client";
// 🔑 고객사 키워드 추가 팝업 (LSH, 2026-12-02 미팅). AI가 못 찾은 고객사 제품을 담당자가 키워드로 더한다.
// 고객사 고르기 + 키워드 입력 + [추가]. 저장은 보고서용 고객사 등록(드라이브 기준, 이 PC 사본)과 같은 곳.
// 키워드가 제품명·식품유형·본문에 나오면 그 고객사에 "검토 필요"로 연결한다(backend match/rules/keyword.py).
// 여는 곳: /collect 위쪽 버튼, 또는 주소 /collect/?keywords=1 (사이드바 링크는 KHS 요청).
import { useCallback, useEffect, useState } from "react";
import { color } from "../../../components/ui/tokens";
import {
  addCustomerWords,
  deleteManualCustomer,
  getCustomers,
  getManualCustomers,
  getManualStatus,
  syncManualCustomers,
  updateManualCustomer,
} from "../../../lib/api/b1/settings";
import type { CustomerSetting, CustomerStoreStatus, ManualCustomerInput } from "../../../lib/types/b1";
import { StoreLine } from "../../settings/_components/ManualCustomers";

const TEXT = {
  title: "🔑 고객사 키워드 추가",
  help: "AI가 놓친 고객사 제품이 있으면 키워드를 더하세요. 제품명·식품유형·본문에 그 단어가 나오면 그 고객사에 '검토 필요'로 연결합니다.",
  customer: "고객사",
  pick: "고객사를 고르세요",
  newOne: "+ 새 고객사",
  newName: "새 고객사 이름",
  words: "키워드 (쉼표로 여러 개)",
  placeholder: "예) 전분, 옥수수",
  add: "추가",
  close: "닫기",
  mine: "담당자가 더한 키워드",
  none: "아직 없음",
  auto: "이미 판단에 쓰는 품목·유형",
  removeOne: (w: string) => `'${w}' 지우기`,
  saved: "저장했습니다. 이번 주 결과에 반영하려면 [이번 주 자동 수집·분석]을 다시 누르세요.",
  short: "두 글자 이상 키워드만 판단에 씁니다.",
} as const;

const NEW = "__new__";
const list = (s: string) => s.split(/[,\n;]/).map((x) => x.trim()).filter(Boolean);

function toInput(r: CustomerSetting, words: string[]): ManualCustomerInput {
  return {
    display_name: r.display_name,
    products: r.products,
    base_id: r.base_id,
    domain: r.domain,
    food_types: r.food_types,
    origins: r.origins,
    makers: r.makers,
    words,
  };
}

export function KeywordPopup({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [customers, setCustomers] = useState<CustomerSetting[]>([]);
  const [regs, setRegs] = useState<CustomerSetting[]>([]); // 보고서용 고객사 등록(담당자 입력)
  const [store, setStore] = useState<CustomerStoreStatus | null>(null);
  const [pick, setPick] = useState("");
  const [name, setName] = useState("");
  const [words, setWords] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [cs, rs, st] = await Promise.all([getCustomers(), getManualCustomers(), getManualStatus()]);
    setCustomers(cs);
    setRegs(rs);
    setStore(st);
  }, []);
  useEffect(() => {
    load().catch((e: unknown) => setError(e instanceof Error ? e.message : "오류"));
  }, [load]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const chosen = customers.find((c) => c.customer_id === pick) ?? null;
  // 계약 고객사면 base_id로, 새 고객사(등록에서 온 카드)면 자기 ID로 등록을 찾는다
  const reg = regs.find((r) => (chosen?.manual ? r.customer_id === pick : r.base_id === pick)) ?? null;
  const finalName = chosen ? chosen.display_name : pick === NEW ? name.trim() : "";

  const run = async (job: () => Promise<unknown>) => {
    setError(null);
    try {
      await job();
      await load();
      setMsg(TEXT.saved);
      onSaved();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "오류");
    }
  };

  const add = () =>
    run(async () => {
      const base = chosen && !chosen.manual ? chosen.customer_id : null;
      await addCustomerWords({
        display_name: finalName, products: "", base_id: base, domain: null,
        food_types: [], origins: [], makers: [], words: list(words),
      });
      setWords("");
    });

  const remove = (w: string) =>
    run(async () => {
      if (!reg) return;
      const left = reg.words.filter((x) => x !== w);
      const empty = !left.length && !reg.products.trim() && !reg.food_types.length && !reg.makers.length;
      if (empty) await deleteManualCustomer(reg.customer_id);
      else await updateManualCustomer(reg.customer_id, toInput(reg, left));
    });

  const autoWords = chosen ? [...new Set(chosen.keywords.map((k) => k.food_type))] : [];

  return (
    <div
      onClick={onClose}
      style={{ position: "fixed", inset: 0, background: "rgba(15, 42, 68, 0.35)", zIndex: 100, display: "flex", alignItems: "flex-start", justifyContent: "center", padding: "8vh 16px" }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={TEXT.title}
        onClick={(e) => e.stopPropagation()}
        style={{ width: 520, maxWidth: "100%", maxHeight: "80vh", overflowY: "auto", background: color.surface, borderRadius: 14, boxShadow: "0 8px 24px rgba(15, 42, 68, 0.2)", padding: 20, boxSizing: "border-box" }}
      >
        <div style={{ display: "flex", alignItems: "center" }}>
          <div style={{ fontWeight: 800, fontSize: 17, flex: 1 }}>{TEXT.title}</div>
          <button type="button" onClick={onClose} aria-label={TEXT.close}>✕</button>
        </div>
        <p style={{ margin: "6px 0 10px", fontSize: 13, color: color.muted }}>{TEXT.help}</p>
        <StoreLine store={store} onRetry={() => void syncManualCustomers().then(setStore).catch(() => undefined)} />

        <label style={{ display: "block", marginTop: 10 }}>
          {TEXT.customer}
          <select value={pick} onChange={(e) => { setPick(e.target.value); setMsg(null); }} style={{ display: "block", width: "100%", marginTop: 4 }}>
            <option value="">{TEXT.pick}</option>
            {customers.map((c) => (
              <option key={c.customer_id} value={c.customer_id}>
                {c.virtual ? "[가상] " : ""}{c.display_name}{c.persona ? ` · ${c.persona}` : ""}
              </option>
            ))}
            <option value={NEW}>{TEXT.newOne}</option>
          </select>
        </label>
        {pick === NEW && (
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder={TEXT.newName} style={{ width: "100%", marginTop: 6, boxSizing: "border-box" }} />
        )}

        <label style={{ display: "block", marginTop: 10 }}>
          {TEXT.words}
          <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
            <input
              value={words}
              onChange={(e) => setWords(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && finalName && list(words).length) void add(); }}
              placeholder={TEXT.placeholder}
              style={{ flex: 1, minWidth: 0 }}
            />
            <button type="button" className="primary" onClick={() => void add()} disabled={!finalName || !list(words).length}>
              {TEXT.add}
            </button>
          </div>
        </label>
        <small style={{ color: color.muted }}>{TEXT.short}</small>

        {pick && pick !== NEW && (
          <div style={{ marginTop: 12 }}>
            <div style={{ fontWeight: 700, fontSize: 14 }}>{TEXT.mine}</div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, margin: "6px 0" }}>
              {(reg?.words ?? []).length === 0 && <small style={{ color: color.muted }}>{TEXT.none}</small>}
              {(reg?.words ?? []).map((w) => (
                <span key={w} style={{ display: "inline-flex", alignItems: "center", gap: 4, padding: "1px 8px", borderRadius: 999, border: `1px solid ${color.warning}`, color: color.text, fontSize: 13 }}>
                  🔑 {w}
                  <button type="button" onClick={() => void remove(w)} aria-label={TEXT.removeOne(w)} title={TEXT.removeOne(w)} style={{ border: "none", background: "none", padding: 0, cursor: "pointer", color: color.muted }}>
                    ✕
                  </button>
                </span>
              ))}
            </div>
            {autoWords.length > 0 && (
              <small style={{ color: color.muted, display: "block" }}>
                {TEXT.auto}: {autoWords.join(", ")}
              </small>
            )}
          </div>
        )}

        {error && <p role="alert" style={{ color: color.danger, margin: "10px 0 0" }}>{error}</p>}
        {msg && !error && <p style={{ color: color.success, margin: "10px 0 0" }}>✔ {msg}</p>}
        <div style={{ textAlign: "right", marginTop: 14 }}>
          <button type="button" onClick={onClose}>{TEXT.close}</button>
        </div>
      </div>
    </div>
  );
}
