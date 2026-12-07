"use client";
// 법령 카드의 🏢 관련 고객사 (LSH, B1-13 · 12-07 기업 요청). 부적합 카드(ReviewItem)의 고객사 칸과 같은 모양.
// - AI 후보: 법령명·요지·조문에 나온 식품유형·담당자 키워드 → 늘 △ 검토 필요 (backend law/customers.py)
// - [+ 고객사 추가 ▾] · [고객사 전체에 넣기] · [제외] · [다시 포함]
// - 메일로 가는 건 법령을 [✔ 확인](기간 안)·[재안내 허용](기간 밖)한 뒤, 제외하지 않은 고객사 (b2가 GET /law/customers로 읽음)
import { useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { setLawCustomers } from "../../../lib/api/b1/law";
import type { CustomerSetting, LawMatchRow } from "../../../lib/types/b1";
import { customerLabel, customerTags } from "./customerLabel";
import { HelpTip } from "./HelpTip";
import { matchTipLines } from "./ruleGuide";

const TEXT = {
  title: "🏢 관련 고객사",
  none: "AI가 찾은 고객사 없음 · 필요하면 직접 추가",
  add: "+ 고객사 추가",
  addAll: (n: number, skipped: number) => `고객사 전체에 넣기 (${n}곳 추가${skipped ? ` · 가상 ${skipped}곳 제외` : ""})`,
  exclude: "제외",
  include: "다시 포함",
  sure: "✔ 관련",
  maybe: "△ 검토 필요 (AI 후보)",
  excluded: "담당자가 제외",
  added: "담당자가 추가",
  mailHint: "법령을 [✔ 확인](기간 안)하거나 [재안내 허용](기간 밖)하면, 제외하지 않은 고객사 메일에 들어갑니다",
  saving: "저장 중…",
};
const ALL = "__all__";

type State = "sure" | "maybe" | "off";

function stateOf(m: LawMatchRow): State {
  const on = m.final_matched ?? m.ai_matched;
  if (!on) return "off";
  return m.final_matched === true ? "sure" : "maybe";
}

export function LawCustomers({
  runId,
  lawId,
  rows,
  customers,
  onSaved,
}: {
  runId: number;
  lawId: string;
  rows: LawMatchRow[];
  customers: CustomerSetting[];
  onSaved: (lawId: string, rows: LawMatchRow[]) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const linked = new Set(rows.map((m) => m.customer_id));
  const addable = customers.filter((c) => !linked.has(c.customer_id));
  // 고객사 전체: 이미 ✔ 관련인 곳만 빼고 모두 관련으로 확정. 실제 고객사가 있으면 [가상]은 넣지 않는다.
  const real = customers.some((c) => !c.virtual);
  const sureIds = new Set(rows.filter((m) => stateOf(m) === "sure").map((m) => m.customer_id));
  const toAll = customers.filter((c) => (!real || !c.virtual) && !sureIds.has(c.customer_id));
  const skipped = real ? customers.filter((c) => c.virtual).length : 0;

  async function save(ids: string[], matched: boolean) {
    setBusy(true);
    setError(null);
    try {
      onSaved(lawId, await setLawCustomers(runId, lawId, ids, matched));
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장하지 못했습니다");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section style={{ border: `1px solid ${color.border}`, borderRadius: 8, padding: space.sm }}>
      <div style={{ display: "flex", alignItems: "center", gap: space.xs, marginBottom: 4 }}>
        <strong style={{ fontSize: 13 }}>{TEXT.title}</strong>
        <HelpTip lines={[TEXT.mailHint]} />
        {busy && <small style={{ color: color.muted }}>{TEXT.saving}</small>}
        {error && <small role="alert" style={{ color: color.danger }}>✖ {error}</small>}
      </div>
      {rows.length === 0 && <small style={{ color: color.muted }}>{TEXT.none}</small>}
      {rows.map((m) => {
        const st = stateOf(m);
        const fg = st === "sure" ? color.success : st === "maybe" ? color.warning : color.muted;
        const c = customers.find((x) => x.customer_id === m.customer_id);
        return (
          <div key={m.customer_id} style={{ display: "flex", alignItems: "center", gap: space.sm, padding: "4px 0", borderTop: `1px dashed ${color.border}` }}>
            <div style={{ flex: 1, minWidth: 0, fontSize: 13 }}>
              <strong style={{ textDecoration: st === "off" ? "line-through" : undefined, color: st === "off" ? color.muted : color.text }}>
                {[c ? customerTags(c) : "", m.customer_name].filter(Boolean).join(" ")}
              </strong>{" "}
              <HelpTip lines={matchTipLines(m)} />{" "}
              <small style={{ color: fg, fontWeight: 700 }}>{st === "sure" ? TEXT.sure : st === "maybe" ? TEXT.maybe : TEXT.excluded}</small>
              {m.final_matched === true && !m.ai_matched && <small style={{ color: color.warning }}> · {TEXT.added}</small>}
            </div>
            <button type="button" disabled={busy} onClick={() => void save([m.customer_id], st === "off")}>
              {st === "off" ? TEXT.include : TEXT.exclude}
            </button>
          </div>
        );
      })}
      {(addable.length > 0 || toAll.length > 0) && (
        <select
          aria-label={TEXT.add}
          disabled={busy}
          value=""
          onChange={(ev) => {
            const id = ev.target.value;
            if (id === ALL) void save(toAll.map((c) => c.customer_id), true);
            else if (id) void save([id], true);
          }}
          style={{ marginTop: space.xs, maxWidth: "100%" }}
        >
          <option value="">{TEXT.add}</option>
          {toAll.length > 0 && <option value={ALL}>{TEXT.addAll(toAll.length, skipped)}</option>}
          {addable.map((c) => (
            <option key={c.customer_id} value={c.customer_id}>
              {customerLabel(c)}
            </option>
          ))}
        </select>
      )}
    </section>
  );
}
