"use client";
// 법령 카드의 🏢 고객사 판단 (LSH, B1-13 · 12-07 기업 요청). 12-08: 부적합·검사지시 카드(ReviewItem)와 같은 줄 모양.
// - AI 후보: 법령명·요지·조문에 나온 식품유형·담당자 키워드 → △ 검토 필요 (backend law/customers.py)
// - 줄마다 [✔ 넣기](후보를 확정) · [제외] · [다시 포함], 아래 [+ 고객사 추가](전체 포함)
// - ✔ 관련 고객사가 하나라도 있으면 법령이 메일로 간다. 없으면 "관련 고객사가 없습니다" (b2는 GET /law/customers로 읽음)
import { useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { useLocked } from "./locked";
import { setLawCustomers } from "../../../lib/api/b1/law";
import type { CustomerSetting, LawMatchRow } from "../../../lib/types/b1";
import { ALL, CustomerAdd } from "./CustomerAdd";
import { HelpTip } from "./HelpTip";
import { matchTipLines } from "./ruleGuide";

const TEXT = {
  none: "관련 고객사가 없습니다. 아래에서 고객사를 추가하면 메일로 갑니다",
  confirm: "✔ 넣기",
  confirmHint: "이 고객사를 관련으로 확정합니다 (메일로 갑니다)",
  exclude: "제외",
  include: "다시 포함",
  sure: "✔ 관련",
  maybe: "△ 검토 필요 (AI 후보)",
  excluded: "담당자가 제외",
  added: "담당자가 추가",
  saving: "저장 중…",
};

type State = "sure" | "maybe" | "off";

function stateOf(m: LawMatchRow): State {
  const on = m.final_matched ?? m.ai_matched;
  if (!on) return "off";
  return m.final_matched === true || m.confidence === "high" ? "sure" : "maybe";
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
  onSaved: () => Promise<void>; // 저장 뒤 보드를 다시 읽는다 (메일로 칩·판정이 같이 바뀐다)
}) {
  const [busy, setBusy] = useState(false);
  const locked = useLocked(); // 마감한 주차는 잠금 (locked.ts)
  const off = busy || locked;
  const [error, setError] = useState<string | null>(null);
  const linked = new Set(rows.map((m) => m.customer_id));
  // 12-12 KHW: 제외(무관)한 고객사도 다시 고를 수 있게 둔다(고르면 관련으로 넣기와 같다)
  const offIds = new Set(rows.filter((m) => stateOf(m) === "off").map((m) => m.customer_id));
  const addable = customers.filter((c) => !linked.has(c.customer_id) || offIds.has(c.customer_id));
  // 고객사 전체: 이미 ✔ 관련인 곳만 빼고 모두 관련으로 확정. 실제 고객사가 있으면 [가상]은 넣지 않는다.
  const real = customers.some((c) => !c.virtual);
  const sureIds = new Set(rows.filter((m) => stateOf(m) === "sure").map((m) => m.customer_id));
  const toAll = customers.filter((c) => (!real || !c.virtual) && !sureIds.has(c.customer_id));
  const skipped = real ? customers.filter((c) => c.virtual).length : 0;

  async function save(ids: string[], matched: boolean) {
    setBusy(true);
    setError(null);
    try {
      await setLawCustomers(runId, lawId, ids, matched);
      await onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장하지 못했습니다");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {rows.length === 0 && <small style={{ color: color.muted }}>{TEXT.none}</small>}
      {rows.map((m) => {
        const st = stateOf(m);
        const fg = st === "sure" ? color.success : st === "maybe" ? color.warning : color.muted;
        const c = customers.find((x) => x.customer_id === m.customer_id);
        return (
          <div key={m.customer_id} style={{ display: "flex", alignItems: "flex-start", gap: space.sm, padding: "4px 0", borderTop: `1px dashed ${color.border}` }}>
            <div style={{ flex: 1, minWidth: 0, fontSize: 13 }}>
              <strong
                style={{
                  textDecoration: st === "off" ? "line-through" : undefined,
                  color: st === "off" ? color.muted : c?.manual ? color.primary : color.text,
                }}
              >
                {m.customer_name}
              </strong>
              {st !== "off" && m.products.length > 0 && <span style={{ color: color.muted }}>({m.products.join(", ")})</span>}{" "}
              <HelpTip lines={matchTipLines(m)} />{" "}
              <small style={{ color: fg, fontWeight: 700 }}>{st === "sure" ? TEXT.sure : st === "maybe" ? TEXT.maybe : TEXT.excluded}</small>
              {m.final_matched === true && !m.ai_matched && <small style={{ color: color.warning }}> · {TEXT.added}</small>}
            </div>
            {st === "maybe" && (
              <button type="button" className="primary" title={TEXT.confirmHint} disabled={off} onClick={() => void save([m.customer_id], true)} style={{ fontSize: 12 }}>
                {TEXT.confirm}
              </button>
            )}
            {st === "off" ? (
              <button type="button" disabled={off} onClick={() => void save([m.customer_id], true)} style={{ fontSize: 12 }}>
                {TEXT.include}
              </button>
            ) : (
              <button type="button" disabled={off} onClick={() => void save([m.customer_id], false)} style={{ fontSize: 12 }}>
                {TEXT.exclude}
              </button>
            )}
          </div>
        );
      })}
      <CustomerAdd
        addable={addable}
        toAll={toAll}
        skipped={skipped}
        disabled={off}
        onPick={(id) => void save(id === ALL ? toAll.map((x) => x.customer_id) : [id], true)}
      />
      {busy && <small style={{ color: color.muted, marginLeft: space.xs }}>{TEXT.saving}</small>}
      {error && <small role="alert" style={{ color: color.danger, display: "block" }}>✖ {error}</small>}
    </div>
  );
}
