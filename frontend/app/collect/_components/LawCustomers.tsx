"use client";
// 법령 카드의 🏢 관련 고객사 (LSH, B1-13 · 12-07 기업 요청). 12-08부터 한 줄 칩 모양.
// - AI 후보: 법령명·요지·조문에 나온 식품유형·담당자 키워드 → 늘 △ 검토 필요 (backend law/customers.py)
// - [+ 추가 ▾](전체 포함) · 칩 ✕ = 제외 · 제외한 칩 누르기 = 다시 포함
// - 메일로 가는 건 법령을 [✔ 확인](기간 안)·[재안내 허용](기간 밖)한 뒤, 제외하지 않은 고객사 (b2가 GET /law/customers로 읽음)
import { useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { setLawCustomers } from "../../../lib/api/b1/law";
import type { CustomerSetting, LawMatchRow } from "../../../lib/types/b1";
import { ALL, CustomerAdd } from "./CustomerAdd";
import { matchTipLines } from "./ruleGuide";

const TEXT = {
  none: "AI 후보 없음",
  exclude: "제외",
  include: "다시 포함",
  sure: "✔ 관련",
  maybe: "△ 검토 필요 (AI 후보)",
  excluded: "담당자가 제외",
  added: "담당자가 추가",
  mailHint: "법령을 [✔ 확인](기간 안)하거나 [재안내 허용](기간 밖)하면, 제외하지 않은 고객사 메일에 들어갑니다",
  saving: "저장 중…",
};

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

  // 12-08 B6: 줄마다 쓰던 상태 글자 대신 칩 하나. 점 색 = 상태(초록 ✔ 관련 · 주황 △ AI 후보),
  // ✕ = 제외, 제외한 칩(취소선)을 누르면 다시 포함. 판단 근거는 칩에 마우스를 올리면 보인다.
  return (
    <div style={{ display: "flex", alignItems: "center", gap: space.xs, flexWrap: "wrap" }}>
      <span title={TEXT.mailHint} style={{ fontSize: 13 }}>
        🏢
      </span>
      {rows.length === 0 && <small style={{ color: color.muted }}>{TEXT.none}</small>}
      {rows.map((m) => {
        const st = stateOf(m);
        const dot = st === "sure" ? color.success : st === "maybe" ? color.warning : color.border;
        const c = customers.find((x) => x.customer_id === m.customer_id);
        const tip = [
          st === "sure" ? TEXT.sure : st === "maybe" ? TEXT.maybe : `${TEXT.excluded} · ${TEXT.include}`,
          ...(m.final_matched === true && !m.ai_matched ? [TEXT.added] : []),
          ...matchTipLines(m),
        ].join("\n");
        return (
          <span
            key={m.customer_id}
            title={tip}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 4,
              padding: "1px 8px",
              borderRadius: 999,
              border: `1px solid ${color.border}`,
              background: color.surface,
              fontSize: 13,
            }}
          >
            <button
              type="button"
              disabled={busy || st !== "off"}
              onClick={() => void save([m.customer_id], true)}
              style={{
                all: "unset",
                cursor: st === "off" ? "pointer" : "default",
                textDecoration: st === "off" ? "line-through" : undefined,
                color: st === "off" ? color.muted : c?.manual ? color.primary : color.text,
              }}
            >
              <span style={{ color: dot }}>●</span> {m.customer_name}
            </button>
            {st !== "off" && (
              <button
                type="button"
                aria-label={`${m.customer_name} ${TEXT.exclude}`}
                disabled={busy}
                onClick={() => void save([m.customer_id], false)}
                style={{ all: "unset", cursor: "pointer", color: color.muted, fontSize: 11 }}
              >
                ✕
              </button>
            )}
          </span>
        );
      })}
      <CustomerAdd
        addable={addable}
        toAll={toAll}
        skipped={skipped}
        disabled={busy}
        onPick={(id) => void save(id === ALL ? toAll.map((c) => c.customer_id) : [id], true)}
      />
      {busy && <small style={{ color: color.muted }}>{TEXT.saving}</small>}
      {error && <small role="alert" style={{ color: color.danger }}>✖ {error}</small>}
    </div>
  );
}
