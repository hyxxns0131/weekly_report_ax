"use client";
// 항목 카드 하나 (LSH, /collect ② 확인·수정, B1-08·B1-11 · 12-03 PR D).
// 한 카드 안에서 위→아래로: 판정 바꾸기 → 📢 공지 내용(원문) → 🏢 고객사 판단(추가·제외).
// "공지 내용"(무슨 일이 있었나)과 "이 고객사 사유"(왜 우리 고객사와 관련 있나)를 칸으로 나눈다.
// 바꾸면 백엔드가 아래 단계를 다시 실행하고(AGENTS.md 5-6), 보드를 다시 불러온다.
import { useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { setLabel } from "../../../lib/api/b1/classify";
import { setMatch } from "../../../lib/api/b1/match";
import type { AiSummary, CustomerSetting, ItemRow, MatchRow } from "../../../lib/types/b1";
import { AiSummaryBox } from "./AiSummaryBox";
import { HelpTip } from "./HelpTip";
import { matchTipLines } from "./ruleGuide";
import { customerTags } from "./customerLabel";
import { ALL, CustomerAdd } from "./CustomerAdd";
import { showToast } from "./Toast";
import type { Category, Label } from "../../../lib/types/core";

const TEXT = {
  tags: {
    unfit: "부적합",
    inspection_order: "검사지시",
    law_change: "법령",
    policy_news: "정책",
    other: "기타",
  } satisfies Record<Category, string>,
  // 판정 버튼: 지금 묶음에서 갈 수 있는 쪽만 (12-04 사용자 결정). 검토 필요는 "아직 안 정함" 상태라
  // 담당자가 고르는 선택지가 아니다. 관련 카드 → [무관으로], 무관 카드 → [관련으로], 검토 필요 → 둘 다.
  moves: {
    relevant: ["irrelevant"],
    review_needed: ["relevant", "irrelevant"],
    irrelevant: ["relevant"],
  } satisfies Record<Label, Label[]>,
  moveText: { relevant: "✔ 관련으로", irrelevant: "✖ 무관으로", review_needed: "" } satisfies Record<Label, string>,
  moveHint: { relevant: "메일로 보낼 항목으로 옮깁니다", irrelevant: "보내지 않음으로 옮깁니다", review_needed: "" } satisfies Record<Label, string>,
  byAi: "AI 판단",
  byStaff: (who: string | null) => `담당자 확정${who ? ` (${who})` : ""}`,
  notice: "📢 공지 내용",
  customers: "🏢 고객사 판단",
  noCustomer: "연결된 고객사 없음",
  movedOut: "받을 고객사가 없어 무관으로 옮겼어요",
  exclude: "제외",
  include: "다시 포함",
  // 12-09: △ 고객사를 고객사마다 관련·무관으로 정한다. 하나라도 △면 카드 전체가 검토 필요
  pickRelevant: "✔ 관련",
  pickIrrelevant: "✖ 무관",
  pickHint: "이 고객사만 정합니다. △ 고객사가 모두 정해져야 카드가 메일로 보낼 항목으로 갑니다",
  howToDecide: [
    "아래 '🏢 고객사 판단'에서 고객사마다 [✔ 관련] · [✖ 무관]으로 정합니다.",
    "△ 고객사가 하나라도 남으면 카드 전체가 '검토 필요'에 있고, 다른 고객사(✔)에게도 메일이 가지 않습니다.",
    "△를 모두 정하면: 관련 고객사는 '메일로 보낼 항목'에, 무관으로 정한 고객사는 '보내지 않음'에 같은 카드로 보입니다.",
    "고객사가 걸린 카드는 이 [관련으로] · [무관으로] 버튼이 회색으로 잠깁니다. 아래 고객사 줄에서 정해 주세요.",
    "고객사가 하나도 없는 카드(식약처 공지 등)만 이 버튼으로 정합니다.",
  ],
  lockedHint: "고객사가 걸린 카드는 아래 고객사 줄의 [✔ 관련] · [✖ 무관]으로 정합니다",
  splitSure: "제외한 고객사는 '보내지 않음' 묶음에 따로 보입니다",
  splitOff: "이 카드의 다른 고객사는 '메일로 보낼 항목'에 있습니다. 여기는 제외한 고객사만",
  excluded: "담당자가 제외",
  added: "담당자가 추가",
  sure: "✔ 관련",
  maybe: "△ 검토 필요",
  open: "원문 보기 ↗",
  saving: "저장 중…",
  missing: "확인 필요",
  fields: {
    date: "일자",
    country: "원산지",
    food: "식품유형",
    product: "제품",
    maker: "제조사",
    violation: "위반 내역",
    office: "처리기관",
  },
};
const MARK = " · 고객사 판단: "; // backend classify/by_customer.py MARK
// 요약을 붙이는 공문·법령 소식 (backend law/ai_summary.py NOTICE_SOURCES·NOTICE_CATEGORIES)
const NOTICE_SOURCES = new Set(["mfds_notice", "gmail_inbox", "impfood_law_policy"]);
const NOTICE_CATEGORIES = new Set<Category>(["law_change", "policy_news"]);
const TARGET = new Set<Category>(["unfit", "inspection_order"]);

type MatchState = "sure" | "maybe" | "off";

function stateOf(m: MatchRow): MatchState {
  const on = m.final_matched ?? m.ai_matched;
  if (!on) return "off";
  if (m.final_matched === true || m.confidence === "high") return "sure";
  return "maybe";
}

/** 선별 사유 "Q1 수입식품 목록 출처 · 고객사 판단: 관련 고객사 없음" → 사람이 읽는 한 줄 */
function reasonText(aiReason: string): string {
  const [base, byCustomer] = aiReason.split(MARK);
  return byCustomer ? byCustomer : base;
}

function Fact({ label, value, wide }: { label: string; value: string | null; wide?: boolean }) {
  return (
    <div style={{ gridColumn: wide ? "1 / -1" : undefined, minWidth: 0 }}>
      <small style={{ color: color.muted }}>{label}</small>
      <div style={{ fontSize: 13, wordBreak: "break-word", color: value ? color.text : color.muted }}>{value ?? TEXT.missing}</div>
    </div>
  );
}

function LabelSwitch({
  current,
  onPick,
  disabled,
  locked = false,
}: {
  current: Label;
  onPick: (l: Label) => void;
  disabled: boolean;
  locked?: boolean; // 고객사가 걸린 카드: 회색, 누를 수 없음 (12-09)
}) {
  const tone: Record<Label, string> = { relevant: color.success, review_needed: color.warning, irrelevant: color.muted };
  return (
    <div role="group" aria-label="판정 옮기기" style={{ display: "inline-flex", gap: space.xs }}>
      {TEXT.moves[current].map((to) => (
        <button
          key={to}
          type="button"
          title={locked ? TEXT.lockedHint : TEXT.moveHint[to]}
          disabled={disabled || locked}
          onClick={() => onPick(to)}
          style={{
            padding: "4px 10px",
            fontWeight: 700,
            color: locked ? color.muted : tone[to],
            border: `1px solid ${locked ? color.border : tone[to]}`,
            borderRadius: 8,
            background: locked ? color.frame : color.surface,
            cursor: locked ? "not-allowed" : undefined,
            opacity: locked ? 0.6 : undefined,
          }}
        >
          {TEXT.moveText[to]}
        </button>
      ))}
    </div>
  );
}

export function ReviewItem({
  row,
  matches,
  customers,
  onChanged,
  summary,
  summarizing = false,
  show,
}: {
  row: ItemRow;
  matches: MatchRow[];
  /** 12-09: 카드가 관련·무관 묶음에 나뉘어 보일 때 그 묶음의 고객사만 (sure = ✔, off = 제외) */
  show?: "sure" | "off";
  customers: CustomerSetting[];
  onChanged: () => Promise<void>;
  summary?: AiSummary;
  summarizing?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // 12-07: 카드 자체 접기는 없앴다. 묶음(메일로 보낼 항목 등)을 펼치면 카드 내용이 바로 다 보인다.
  const sel = row.selection;
  if (!sel) return null;
  const saved = sel.final_label ?? sel.ai_label;
  // 12-09: △ 고객사가 하나라도 남으면 카드 전체가 검토 필요 (backend result.review_left와 같은 기준)
  const label: Label = saved !== "irrelevant" && matches.some((m) => stateOf(m) === "maybe") ? "review_needed" : saved;
  const category = sel.final_category ?? sel.ai_category;
  const e = row.extracted;
  const title = e?.product_name_ko ?? e?.product_name_en ?? row.raw.title;
  const toneOf: Record<Label, string> = { relevant: color.success, review_needed: color.warning, irrelevant: color.border };
  const linked = new Set(matches.map((m) => m.customer_id));
  const addable = customers.filter((c) => !linked.has(c.customer_id));
  // [고객사 전체] (12-07): 모든 고객사에 알릴 공지용. 이미 '✔ 관련'인 고객사를 뺀 전부를 '관련'으로 확정한다.
  // 아직 없는 고객사 + 제외해 둔 고객사 + '△ 검토 필요' 고객사(검토 필요는 고객사 메일에서 빠지므로, #110 리뷰).
  // 실제 고객사가 있으면 [가상](시연용) 고객사는 넣지 않는다.
  const real = customers.some((c) => !c.virtual);
  const sureIds = new Set(matches.filter((m) => stateOf(m) === "sure").map((m) => m.customer_id));
  const toAll = customers.filter((c) => (!real || !c.virtual) && !sureIds.has(c.customer_id));
  const notice = !TARGET.has(category) && (NOTICE_CATEGORIES.has(category) || NOTICE_SOURCES.has(row.raw.source));

  async function run(fn: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await onChanged();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "저장하지 못했습니다");
      return false;
    } finally {
      setBusy(false);
    }
  }

  // 마지막 고객사를 빼면 서버가 카드를 무관으로 옮긴다(backend match/router.py follow_customers).
  // 카드가 사라져 보이므로 그 순간 알림 + [되돌리기]를 띄운다 (12-08 B1, 늘 보이던 ⚠ 문구 대신).
  async function exclude(cid: string) {
    const last = label !== "irrelevant" && !matches.some((m) => m.customer_id !== cid && stateOf(m) !== "off");
    if ((await run(() => setMatch(row.raw.id, cid, false))) && last) {
      showToast(TEXT.movedOut, async () => {
        await setMatch(row.raw.id, cid, true);
        await onChanged();
      });
    }
  }

  return (
    <article
      style={{
        background: color.card,
        border: `1px solid ${color.border}`,
        borderLeft: `4px solid ${toneOf[label]}`,
        borderRadius: 10,
        padding: `${space.sm}px ${space.md}px`,
        boxShadow: color.shadow,
      }}
    >
      {/* 머리줄: 무엇인가 + 판정 */}
      <div style={{ display: "flex", alignItems: "center", gap: space.sm, flexWrap: "wrap" }}>
        <span style={{ fontSize: 12, fontWeight: 700, color: color.info, border: `1px solid ${color.info}`, borderRadius: 4, padding: "0 5px" }}>
          {TEXT.tags[category]}
        </span>
        <span style={{ flex: 1, minWidth: 160, fontWeight: 700, wordBreak: "break-word" }}>
          {title}
          {e?.origin_country && <span style={{ fontWeight: 400, color: color.muted }}> · {e.origin_country}</span>}
        </span>
        {/* 12-09: 고객사가 걸린 카드는 고객사 줄의 [✔ 관련]·[✖ 무관]으로 정한다. 카드 버튼은 고객사가 없을 때만 눌린다 */}
        <LabelSwitch current={label} disabled={busy} locked={matches.length > 0} onPick={(l) => void run(() => setLabel(row.raw.id, l))} />
        <HelpTip lines={TEXT.howToDecide} />
      </div>
      <div style={{ marginTop: 2, display: "flex", gap: space.sm, flexWrap: "wrap", alignItems: "center" }}>
        <small style={{ color: sel.final_label ? color.warning : color.info, fontWeight: 700 }}>
          {sel.final_label ? TEXT.byStaff(sel.reviewed_by) : TEXT.byAi}
        </small>
        <small style={{ color: color.muted }}>{reasonText(sel.ai_reason)}</small>
        {busy && <small style={{ color: color.muted }}>{TEXT.saving}</small>}
        {error && <small role="alert" style={{ color: color.danger }}>✖ {error}</small>}
      </div>

      {/* 공지 내용 · 고객사 판단 (늘 보임) */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 320px), 1fr))", gap: space.md, marginTop: space.sm }}>
          {/* 📢 공지 내용: 원문에 있는 값만 */}
          <section style={{ background: color.frame, borderRadius: 8, padding: space.sm }}>
            <div style={{ display: "flex", alignItems: "center", marginBottom: 4 }}>
              <strong style={{ fontSize: 13, flex: 1 }}>{TEXT.notice}</strong>
              {row.raw.url && (
                <a href={row.raw.url} target="_blank" rel="noreferrer" style={{ fontSize: 12 }}>
                  {TEXT.open}
                </a>
              )}
            </div>
            {notice ? (
              <AiSummaryBox summary={summary} making={summarizing} original={row.raw.body || row.raw.title} url={null} />
            ) : e ? (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "4px 12px" }}>
                <Fact label={TEXT.fields.date} value={row.raw.posted_at} />
                <Fact label={TEXT.fields.country} value={e.origin_country} />
                <Fact label={TEXT.fields.food} value={e.food_type_raw ?? e.food_type_std} />
                <Fact label={TEXT.fields.maker} value={e.maker} />
                <Fact label={TEXT.fields.product} value={[e.product_name_ko, e.product_name_en].filter(Boolean).join(" / ") || null} wide />
                <Fact label={TEXT.fields.violation} value={e.violation} wide />
                {e.office && <Fact label={TEXT.fields.office} value={e.office} />}
              </div>
            ) : (
              <small style={{ whiteSpace: "pre-wrap", display: "block", maxHeight: 120, overflow: "auto" }}>{row.raw.body || row.raw.title}</small>
            )}
          </section>

          {/* 🏢 고객사 판단: 이 고객사와 왜 관련 있나 + 추가·제외 */}
          <section style={{ border: `1px solid ${color.border}`, borderRadius: 8, padding: space.sm }}>
            <strong style={{ fontSize: 13, display: "block", marginBottom: 4 }}>{TEXT.customers}</strong>
            {show && <small style={{ color: color.muted, display: "block", marginBottom: 4 }}>{show === "sure" ? TEXT.splitSure : TEXT.splitOff}</small>}
            {matches.length === 0 && <small style={{ color: color.muted }}>{TEXT.noCustomer}</small>}
            {matches
              .filter((m) => !show || (show === "sure" ? stateOf(m) !== "off" : stateOf(m) === "off"))
              .map((m) => {
              const st = stateOf(m);
              const fg = st === "sure" ? color.success : st === "maybe" ? color.warning : color.muted;
              return (
                <div key={m.customer_id} style={{ display: "flex", alignItems: "flex-start", gap: space.sm, padding: "4px 0", borderTop: `1px dashed ${color.border}` }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 13 }}>
                      <strong style={{ textDecoration: st === "off" ? "line-through" : undefined, color: st === "off" ? color.muted : color.text }}>
                        {[customerTags(customers.find((c) => c.customer_id === m.customer_id) ?? { virtual: false, manual: false }), m.customer_name]
                          .filter(Boolean)
                          .join(" ")}
                      </strong>
                      {st !== "off" && m.keywords.length > 0 && <span style={{ color: color.muted }}>({m.keywords.join(", ")})</span>}{" "}
                      <HelpTip lines={matchTipLines(m)} />{" "}
                      <small style={{ color: fg, fontWeight: 700 }}>
                        {st === "sure" ? TEXT.sure : st === "maybe" ? TEXT.maybe : TEXT.excluded}
                      </small>
                      {m.final_matched === true && !m.ai_matched && <small style={{ color: color.warning }}> · {TEXT.added}</small>}
                    </div>
                  </div>
                  {st === "off" ? (
                    <button type="button" disabled={busy} onClick={() => void run(() => setMatch(row.raw.id, m.customer_id, true))}>
                      {TEXT.include}
                    </button>
                  ) : st === "maybe" ? (
                    <span style={{ display: "flex", gap: 4 }}>
                      <button type="button" className="primary" title={TEXT.pickHint} disabled={busy} onClick={() => void run(() => setMatch(row.raw.id, m.customer_id, true))}>
                        {TEXT.pickRelevant}
                      </button>
                      <button type="button" title={TEXT.pickHint} disabled={busy} onClick={() => void exclude(m.customer_id)}>
                        {TEXT.pickIrrelevant}
                      </button>
                    </span>
                  ) : (
                    <button type="button" disabled={busy} onClick={() => void exclude(m.customer_id)}>
                      {TEXT.exclude}
                    </button>
                  )}
                </div>
              );
            })}
            <CustomerAdd
              addable={addable}
              toAll={toAll}
              skipped={real ? customers.filter((c) => c.virtual).length : 0}
              disabled={busy}
              onPick={(id) =>
                id === ALL
                  ? // 한 곳씩 차례로 저장한다 (같은 항목의 아래 단계 재실행이 겹치지 않게)
                    void run(async () => {
                      for (const c of toAll) await setMatch(row.raw.id, c.customer_id, true);
                    })
                  : void run(() => setMatch(row.raw.id, id, true))
              }
            />
          </section>
        </div>
    </article>
  );
}
