"use client";
// 법령 카드의 대상 제품·고객사 지침(조건) (LSH, B1-13 · 12-08 기업 피드백, 12-09 사용자 결정).
// - AI 초안: 요약과 함께 만든다 (backend law/ai_summary.py, 프롬프트 law_summary.v2). 근거 문장이 원문에 없으면 '확인 필요'.
// - 담당자가 [수정]으로 고치면 그 값을 쓴다 (law/targets.py, 법령 기준이라 다음 주 재안내에도 그대로).
// - 관련 고객사가 있는데 대상 제품이 '확인 필요'면 법령은 △ 검토 필요 (메일로 안 감). 고객사가 없으면 그냥 "관련 고객사 없음".
import { useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { useLocked } from "./locked";
import { saveLawTarget } from "../../../lib/api/b1/law";
import type { LawMatchRow, LawTarget } from "../../../lib/types/b1";
import { HelpTip } from "./HelpTip";

const TEXT = {
  products: "대상 제품",
  conditions: "고객사 지침",
  unclear: "△ 대상 제품 확인 필요",
  unclearHint: "원문에서 대상 품목을 찾지 못했습니다. 원문을 보고 직접 적어 주세요. 관련 고객사가 있으면 적기 전까지 메일로 가지 않습니다.",
  making: "AI 초안 만드는 중…",
  none: "확인 필요",
  aiLabel: "AI 결과 · 담당자 확인 전",
  staffLabel: "담당자 수정",
  evidence: "AI 근거 문장",
  edit: "수정",
  save: "저장",
  cancel: "취소",
  saving: "저장 중…",
  reset: "AI 초안으로",
  productsPh: "예: 위스키, 브랜디 (모든 식품이면 '식품 전반')",
  conditionsPh: "- 고객사(수입자)가 지켜야 할 표시·서류·기한",
  editHint: "원문에 있는 내용만 적습니다. 둘 다 비우고 저장하면 AI 초안으로 돌아갑니다.",
};

export function LawTargetBox({
  lawId,
  target,
  rows,
  making,
  hasCustomers,
  onSaved,
}: {
  lawId: string;
  target: LawTarget | undefined;
  rows: LawMatchRow[]; // 고객사 판단 줄 (제외하지 않은 고객사의 품목을 앞에 보인다)
  making: boolean;
  hasCustomers: boolean; // 관련 고객사가 있을 때만 '확인 필요'를 경고색으로
  onSaved: () => Promise<void>;
}) {
  const [form, setForm] = useState<{ products: string; conditions: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const locked = useLocked(); // 마감한 주차는 잠금 (locked.ts)
  const off = busy || locked;
  const [err, setErr] = useState("");

  async function store(products: string, conditions: string) {
    setBusy(true);
    setErr("");
    try {
      await saveLawTarget(lawId, products, conditions);
      await onSaved();
      setForm(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "저장하지 못했습니다");
    } finally {
      setBusy(false);
    }
  }

  const t = target;
  const staff = t?.source === "staff" || Boolean(t?.edited_by);
  const label = t && t.source !== "none" && <small style={{ color: color.muted }}>{staff ? TEXT.staffLabel : TEXT.aiLabel}</small>;

  if (form) {
    return (
      <div style={{ display: "grid", gap: space.xs, marginTop: space.sm }}>
        <label style={{ fontSize: 12, fontWeight: 700 }}>
          {TEXT.products}
          <input
            value={form.products}
            onChange={(e) => setForm({ ...form, products: e.target.value })}
            placeholder={TEXT.productsPh}
            style={{ width: "100%", boxSizing: "border-box", fontWeight: 400 }}
          />
        </label>
        <label style={{ fontSize: 12, fontWeight: 700 }}>
          {TEXT.conditions}
          <textarea
            value={form.conditions}
            onChange={(e) => setForm({ ...form, conditions: e.target.value })}
            placeholder={TEXT.conditionsPh}
            rows={3}
            style={{ width: "100%", boxSizing: "border-box", fontWeight: 400 }}
          />
        </label>
        <small style={{ color: color.muted }}>{TEXT.editHint}</small>
        <div style={{ display: "flex", gap: space.sm, alignItems: "center", flexWrap: "wrap" }}>
          <button type="button" className="primary" disabled={off} onClick={() => void store(form.products, form.conditions)}>
            {busy ? TEXT.saving : TEXT.save}
          </button>
          <button type="button" disabled={off} onClick={() => setForm(null)}>
            {TEXT.cancel}
          </button>
          {staff && (
            <button type="button" disabled={off} onClick={() => void store("", "")}>
              {TEXT.reset}
            </button>
          )}
          {err && <small style={{ color: color.danger }}>{err}</small>}
        </div>
      </div>
    );
  }

  const warn = t?.unclear && hasCustomers;
  // 12-09: "A사 물엿 · B사 설탕 (당류, 식용유지류)". 고객사 품목 → 괄호 안에 법령 대상(상위 분류)
  const own = rows
    .filter((m) => (m.final_matched ?? m.ai_matched) && (m.products ?? []).length > 0)
    .map((m) => `${m.customer_name} ${(m.products ?? []).join(", ")}`)
    .join(" · ");
  return (
    <div style={{ marginTop: space.sm, paddingTop: space.xs, borderTop: `1px dashed ${color.border}`, fontSize: 13, display: "grid", gap: 2 }}>
      <div>
        <strong>{TEXT.products}</strong>{" "}
        {!t || t.source === "none" ? (
          <small style={{ color: color.muted }}>{making ? TEXT.making : TEXT.none}</small>
        ) : t.unclear ? (
          <>
            <small style={{ color: warn ? color.warning : color.muted, fontWeight: 700 }}>{TEXT.unclear}</small> <HelpTip lines={[TEXT.unclearHint]} />
          </>
        ) : (
          <>
            {own ? `${own} (${t.products})` : t.products}
            {t.evidence && !staff && (
              <>
                {" "}
                <HelpTip lines={[`${TEXT.evidence}: "${t.evidence}"`]} />
              </>
            )}
          </>
        )}
      </div>
      <div style={{ whiteSpace: "pre-wrap" }}>
        <strong>{TEXT.conditions}</strong> {t?.conditions ? <span>{t.conditions.includes("\n") ? `\n${t.conditions}` : t.conditions}</span> : <small style={{ color: color.muted }}>{TEXT.none}</small>}
      </div>
      <div style={{ display: "flex", gap: space.sm, alignItems: "center" }}>
        <button
          type="button"
          disabled={off}
          onClick={() => setForm({ products: t?.unclear ? "" : (t?.products ?? ""), conditions: t?.conditions ?? "" })}
          style={{ fontSize: 12 }}
        >
          {TEXT.edit}
        </button>
        {label}
      </div>
    </div>
  );
}
