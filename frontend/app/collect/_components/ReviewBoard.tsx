"use client";
// ② 확인·수정 보드 (LSH, /collect · 12-03 PR D). 항목을 판정별 세 묶음으로 나눈다.
//   ✔ 메일로 보낼 항목(관련) → △ 확인이 필요한 항목(검토 필요) → ✖ 무관(접힘)  + 📜 법령 개정
// 메일 탭(b2)은 최종 판정이 "관련"인 항목과 보고 기간 안에 시행된 법령만 받는다
// (backend b1_select/result.py). 위쪽 숫자가 그 건수다.
import Link from "next/link";
import { useEffect, useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { useLocked } from "./locked";
import { getReannounceAllowed, saveLaw, setReannounceAllowed } from "../../../lib/api/b1/law";
import type { AiSummary, CustomerSetting, ItemRow, LawMatchRow, LawTarget, OneClickData } from "../../../lib/types/b1";
import { LawCustomers } from "./LawCustomers";
import { LawTargetBox } from "./LawTargetBox";
import { AiSummaryBox, plainText } from "./AiSummaryBox";
import type { Category, Label, LawChange, Run } from "../../../lib/types/core";
import { HelpTip } from "./HelpTip";
import { ReviewItem } from "./ReviewItem";
import { ToastHost } from "./Toast";

const TEXT = {
  step: "② 확인·수정",
  title: "이번 주 항목 확인하기",
  // 12-08 글자 줄이기: 설명 문장은 (?) 말풍선으로, 요약 막대는 종류별 칩(누르면 거르기) + 상태 두 글자
  desc: "AI가 고객사 기준으로 먼저 나눠 두었습니다. 카드에서 판정과 고객사를 고치면 바로 저장되고, ✔ 관련만 메일 탭으로 넘어갑니다.",
  mail: "📧 메일로",
  mailNone: "아직 없음",
  chipHint: "누르면 아래 목록을 이 종류만 보여 줍니다. 다시 누르면 전체",
  filtering: (name: string) => `${name}만 보는 중`,
  clearFilter: "전체 보기",
  pending: (n: number) => `△ ${n}건 남음`,
  goDrafts: "보고서·메일 →",
  left: (n: number, laws = 0) => [n ? `확인할 항목 ${n}건` : "", laws ? `법령 ${laws}건 고객사 확인 전` : ""].filter(Boolean).join(" · ") + " 남음",
  blocked: (n: number, laws = 0) =>
    [n ? `검토 필요 ${n}건을 ✔ 관련 또는 ✖ 무관으로 정하고` : "", laws ? `법령 ${laws}건의 △ 고객사 후보를 넣거나 제외하면` : ""]
      .filter(Boolean)
      .join(", ") + " 메일 탭으로 넘어갈 수 있습니다",
  // note: 고객사를 빼고 넣으면 카드가 다른 묶음으로 옮겨진다는 주의 (12-04, backend match/router.py follow_customers)
  sections: {
    relevant: {
      icon: "✔",
      title: "메일로 보낼 항목",
      hint: "관련 · 메일 탭으로 넘어갑니다",
      empty: "아직 없습니다. 아래 항목을 [✔ 관련으로] 옮기면 여기로 옵니다.",
      note: "카드의 고객사를 모두 [제외]하면 받을 곳이 없으므로 그 카드는 무관으로 옮겨집니다.",
    },
    review_needed: {
      icon: "△",
      title: "확인이 필요한 항목",
      hint: "검토 필요 · 비슷하지만 확실하지 않음. 카드마다 관련/무관으로 정해 주세요",
      empty: "모두 확인했습니다.",
      note: "고객사를 모두 [제외]하면 그 카드는 무관으로 옮겨집니다. 나중에 맞는 고객사가 생각나면 무관을 펼쳐 그 카드에 고객사를 추가하세요. 관련으로 돌아옵니다.",
    },
    irrelevant: {
      icon: "✖",
      title: "무관",
      hint: "보내지 않음 · 관련 고객사 없음 등. 펼쳐서 사유를 보고 바꿀 수 있습니다",
      empty: "없습니다.",
      note: "카드에 고객사를 추가하거나 [✔ 관련으로]를 누르면 메일로 보낼 항목으로 옮겨집니다.",
    },
  } satisfies Record<Label, { icon: string; title: string; hint: string; empty: string; note: string }>,
  laws: "📜 최신 법령",
  lawWaitCount: (n: number) => `(△ ${n}건 확인 전)`,
  reannounce: "재안내",
  lawHint: "이번 주 법령 = 보고 기간에 공포·고시된 개정. 부적합처럼 고객사로 정합니다: ✔ 관련 고객사가 있으면 그 고객사 메일과 담당자용 요약으로 가고, 없으면 담당자용 요약에만 들어갑니다(고객사 메일에는 안 감). 순서: ① 이번 주 공포·고시(최신순) ② 곧 시행(시행일 가까운 순) ③ 같은 날짜끼리는 영향이 큰(식품 전반·고객사 많은) 개정 먼저",
  reannounceHint: "재안내 a/b = 시행일이 14일 안으로 다가온 지난 개정 b건 중 [재안내]를 켠 수. 켜고 ✔ 관련 고객사가 있어야 메일로 갑니다",
  lawIn: "✔ 메일로",
  lawWait: "△ 고객사 확인",
  lawWaitTarget: "△ 대상 제품 확인",
  lawNoCustomer: "관련 고객사가 없습니다 · 메일로 안 감",
  lawStaffOnly: "관련 고객사 없음 · 담당자용 요약에만",
  lawStaffOnlyHint: "이번 주 새 법령이라 담당자용 요약에는 들어갑니다. 고객사 메일에는 들어가지 않습니다. 보낼 고객사가 있으면 아래에서 추가하세요.",
  allFoods: "식품 전반",
  customersN: (n: number) => `고객사 ${n}곳`,
  impactHint: "영향 범위: 관련 고객사(✔·△, 제외한 곳 빼고) 수. 같은 날짜끼리는 영향이 큰 개정을 위에 둡니다",
  lawBody: "📢 공지 내용",
  lawCustomers: "🏢 고객사 판단",
  open: "원문 보기 ↗",
  allow: "재안내",
  allowOn: "재안내 ✔",
  allowOff: "누르면 재안내 허용을 취소합니다",
  allowHint: "곧 시행되는 지난 개정(시행 14일 안). [재안내]를 켜면 메일 탭 '법령 재안내' 고르기 목록에 나옵니다",
  lawNone: "이번 주 공포·고시된 법령과 곧 시행되는 법령이 없습니다",
  effective: "시행",
  promulgated: "공포·고시",
  edit: "✏️ 수정",
  save: "저장",
  cancel: "취소",
  saving: "저장 중…",
  saved: "✔ 저장했어요 · 담당자 확인으로 바뀌었어요. 메일 탭에서 보고서 조립을 다시 누르면 반영돼요.",
  savedShort: "✔ 저장함",
  lawTag: "법령",
  editHint:"고친 요지가 메일에 들어갑니다. AI가 다시 요약해도 덮어쓰지 않습니다.",
  missing: "확인 필요",
};

type Summaries = Record<string, AiSummary>;

// 메일로 칩 종류 (12-08). 카드 태그(ReviewItem)와 같은 이름. "고시"는 게시판 고시·공지(law_change),
// "법령"은 아래 📜 법령 묶음(법제처 개정)이다.
const KINDS: { key: Category | "law"; name: string }[] = [
  { key: "unfit", name: "부적합" },
  { key: "inspection_order", name: "검사지시" },
  { key: "law_change", name: "고시" },
  { key: "policy_news", name: "정책" },
  { key: "other", name: "기타" },
  { key: "law", name: "법령" },
];
type Kind = (typeof KINDS)[number]["key"];

function labelOf(r: ItemRow): Label | null {
  return r.selection ? (r.selection.final_label ?? r.selection.ai_label) : null;
}

type Show = "sure" | "off";

/** 12-09 사용자 결정: 카드가 들어갈 묶음을 고객사로 정한다.
 *  - △ 고객사(담당자가 관련·무관을 안 정함)가 하나라도 있으면 → 검토 필요 (✔ 고객사가 있어도)
 *  - 관련 카드에 제외(무관)한 고객사가 있으면 → 관련(✔ 고객사만) + 보내지 않음(제외한 고객사만) 두 곳
 *  backend result.review_left·classify/by_customer.label_from과 같은 기준. */
function viewsOf(r: ItemRow, data: OneClickData): { label: Label; show?: Show }[] {
  const l = labelOf(r);
  if (!l) return [];
  if (l === "irrelevant") return [{ label: l }];
  const ms = data.matches.filter((m) => m.item_id === r.raw.id);
  const pending = ms.some((m) => m.final_matched === null && m.ai_matched && m.confidence !== "high");
  if (pending || l === "review_needed") return [{ label: "review_needed" }];
  const off = ms.some((m) => m.final_matched === false);
  return off ? [{ label: "relevant", show: "sure" }, { label: "irrelevant", show: "off" }] : [{ label: "relevant" }];
}

function categoryOf(r: ItemRow): Category {
  return r.selection ? (r.selection.final_category ?? r.selection.ai_category) : "other";
}


/** 이번 주 새 법령인가 (12-08 기업 미팅: 공포·고시일 기준, backend result.py in_period).
 *  공포일이 없으면 시행일, 둘 다 없으면 이번 주. 아니면 재안내 후보(시행일이 14일 안으로 다가온 개정)다. */
function lawInPeriod(law: LawChange, run: Run): boolean {
  const d = law.promulgated_at ?? law.effective_at;
  return d === null || (run.period_start <= d && d <= run.period_end.slice(0, 10));
}

/** 법령 판정 (12-08, backend law/customers.py state = classify/by_customer.label_from).
 *  ✔ 확정 고객사(담당자가 넣음)가 있으면 관련, △ AI 후보만 있으면 검토 필요, 없으면 무관(관련 고객사 없음).
 *  12-09: 확정 고객사가 있어도 대상 제품이 '확인 필요'면 검토 필요. 고객사가 없으면 대상 제품과 상관없이 무관. */
function lawState(rows: LawMatchRow[], target?: LawTarget): Label {
  const sure = (m: LawMatchRow) => (m.final_matched !== null ? m.final_matched : m.ai_matched && m.confidence === "high");
  if (rows.some(sure)) return target?.unclear ? "review_needed" : "relevant";
  if (rows.some((m) => (m.final_matched ?? m.ai_matched) && !sure(m))) return "review_needed";
  return "irrelevant";
}

function lawRows(data: OneClickData, lawId: string): LawMatchRow[] {
  return data.lawMatches.filter((m) => m.item_id === lawId);
}

function lawStateOf(data: OneClickData, lawId: string): Label {
  return lawState(lawRows(data, lawId), data.lawTargets[lawId]);
}

/** 메일 탭으로 가는 법령: ✔ 관련 고객사가 있고, 기간 안이거나 기간 밖이면 [재안내]를 켠 것 (backend law/customers.py to_mail) */
function lawToMail(law: LawChange, run: Run, st: Label, allowedIds: string[]): boolean {
  return st === "relevant" && (lawInPeriod(law, run) || allowedIds.includes(law.id));
}

/** 법령 수 세기: inside = 이번 주, toMail = 이번 주 중 메일로, out = 재안내 후보, allowed = [재안내] 켠 수, mail = 메일로 가는 전부 */
export function lawCounts(
  data: OneClickData,
  run: Run,
  allowedIds: string[],
): { inside: number; toMail: number; wait: number; out: number; allowed: number; mail: number; total: number } {
  const { laws } = data;
  const inLaws = laws.filter((l) => lawInPeriod(l, run));
  const out = laws.filter((l) => !lawInPeriod(l, run));
  const toMail = inLaws.filter((l) => lawToMail(l, run, lawStateOf(data, l.id), allowedIds)).length;
  const outMail = out.filter((l) => lawToMail(l, run, lawStateOf(data, l.id), allowedIds)).length;
  const wait = inLaws.filter((l) => lawStateOf(data, l.id) === "review_needed").length;
  const allowed = out.filter((l) => allowedIds.includes(l.id)).length;
  return { inside: inLaws.length, toMail, wait, out: out.length, allowed, mail: toMail + outMail, total: laws.length };
}

/** 영향 범위 (12-09): 대상 제품이 식품 전반인가 + 관련 고객사 수(✔·△, 제외한 곳은 빼고) */
function lawImpact(data: OneClickData, lawId: string): { all: boolean; customers: number } {
  const t = data.lawTargets[lawId];
  return {
    all: Boolean(t && t.scope === "all" && !t.unclear),
    customers: lawRows(data, lawId).filter((m) => m.final_matched ?? m.ai_matched).length,
  };
}

/** 정렬 (12-09 기업 답변 순서): ① 최근 일주일간 공지된 법령(공포·고시일 최신순)
 *  ② 곧 시행되는 법령(시행일 가까운 순) ③ 여러 화주에 영향을 주는 개정(같은 날짜끼리는
 *  식품 전반 → 관련 고객사 많은 순). 중요도는 AI가 아니라 고객사 판단 숫자로 정한다 */
function sortLaws(laws: LawChange[], run: Run, data: OneClickData): LawChange[] {
  const impact = (l: LawChange) => {
    const x = lawImpact(data, l.id);
    return (x.all ? 1000 : 0) + x.customers;
  };
  return [...laws].sort((a, b) => {
    const ia = lawInPeriod(a, run) ? 0 : 1;
    const ib = lawInPeriod(b, run) ? 0 : 1;
    if (ia !== ib) return ia - ib;
    const byDate =
      ia === 0
        ? (b.promulgated_at ?? b.effective_at ?? "").localeCompare(a.promulgated_at ?? a.effective_at ?? "")
        : (a.effective_at ?? "").localeCompare(b.effective_at ?? "");
    return byDate !== 0 ? byDate : impact(b) - impact(a);
  });
}

function Section({
  label,
  rows,
  data,
  onChanged,
  collapsed,
  summaries,
  summarizing,
  forceOpen = false,
}: {
  label: Label;
  rows: ItemRow[];
  data: OneClickData;
  onChanged: () => Promise<void>;
  collapsed: boolean;
  summaries: Summaries;
  summarizing: boolean;
  forceOpen?: boolean; // 메일로 칩으로 거를 때는 펼쳐 보인다
}) {
  const [opened, setOpen] = useState(!collapsed);
  const open = opened || forceOpen;
  // 검토 필요 "N건 모두 관련/무관" 일괄 버튼은 뺐다 (12-04 사용자 결정): 고객사가 △ 후보뿐인
  // 항목까지 관련이 되어 고객사 확인 없이 메일로 가는 문제가 있어, 카드마다 정한다.
  const s = TEXT.sections[label];
  const fg = label === "relevant" ? color.success : label === "review_needed" ? color.warning : color.muted;
  return (
    <section style={{ marginTop: space.lg }}>
      {/* 12-08 B1: 설명·⚠ 주의는 (?) 말풍선으로. 카드가 무관으로 옮겨지는 순간에는 아래 알림(Toast)이 뜬다 */}
      <div style={{ display: "flex", alignItems: "baseline", gap: space.sm }}>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          style={{ all: "unset", cursor: "pointer", fontSize: 17, fontWeight: 700, color: fg }}
        >
          {open ? "▾" : "▸"} {s.icon} {s.title} {rows.length}건
        </button>
        <HelpTip lines={[s.hint, s.note]} />
      </div>
      {open && (
        <div style={{ display: "grid", gap: space.sm, marginTop: space.sm }}>
          {rows.length === 0 && <small style={{ color: color.muted }}>{s.empty}</small>}
          {rows.map((r) => (
            <ReviewItem
              key={r.raw.id}
              row={r}
              matches={data.matches.filter((m) => m.item_id === r.raw.id)}
              show={viewsOf(r, data).find((v) => v.label === label)?.show}
              customers={data.customers}
              onChanged={onChanged}
              summary={summaries[r.raw.id]}
              summarizing={summarizing}
            />
          ))}
        </div>
      )}
    </section>
  );
}

/** 법령 요지 고치기 (예전 /law 화면 LawDetail에서 옮김). final_summary로 저장, AI 값은 그대로 둔다.
 *  12-08: 메일로 갈지는 고객사로 정하므로 [✔ 확인]은 뺐다. 고친 요지가 있으면 메일에 그것이 들어간다. */
function LawSummaryEdit({ law, current, onChanged }: { law: LawChange; current: string; onChanged: () => Promise<void> }) {
  const [text, setText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const locked = useLocked(); // 마감한 주차는 잠금 (locked.ts)
  const off = busy || locked;
  const [err, setErr] = useState("");
  const [saved, setSaved] = useState(false); // 저장 뒤 안내 (12-03 KHW 피드백)
  const store = async (value: string) => {
    setBusy(true);
    setErr("");
    try {
      await saveLaw(law.id, { final_summary: value.trim() });
      await onChanged();
      setText(null);
      setSaved(true);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  if (text === null) {
    return (
      <div style={{ display: "flex", gap: space.sm, alignItems: "center", flexWrap: "wrap", marginTop: space.xs }}>
        <button
          type="button"
          disabled={off}
          onClick={() => {
            setSaved(false);
            setText(current);
          }}
          style={{ fontSize: 12 }}
        >
          {TEXT.edit}
        </button>
        {saved && (
          <small title={TEXT.saved} style={{ color: color.success, fontWeight: 700 }}>
            {TEXT.savedShort}
          </small>
        )}
        {err && <small style={{ color: color.danger }}>{err}</small>}
      </div>
    );
  }
  return (
    <div style={{ display: "grid", gap: space.xs, marginTop: space.xs }}>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={5} style={{ width: "100%", boxSizing: "border-box" }} />
      <small style={{ color: color.muted }}>{TEXT.editHint}</small>
      <div style={{ display: "flex", gap: space.sm, alignItems: "center" }}>
        <button type="button" className="primary" disabled={off || !text.trim()} onClick={() => void store(text)}>
          {busy ? TEXT.saving : TEXT.save}
        </button>
        <button type="button" disabled={off} onClick={() => setText(null)}>
          {TEXT.cancel}
        </button>
        {err && <small style={{ color: color.danger }}>{err}</small>}
      </div>
    </div>
  );
}

function Laws({
  data,
  run,
  summaries,
  summarizing,
  onChanged,
  allowedIds,
  setAllowedIds,
  forceOpen = false,
}: {
  data: OneClickData;
  run: Run;
  summaries: Summaries;
  summarizing: boolean;
  onChanged: () => Promise<void>;
  allowedIds: string[]; // 재안내 허용 목록 (보드가 읽어 메일로 칩과 같이 쓴다)
  setAllowedIds: (ids: string[]) => void;
  forceOpen?: boolean;
}) {
  const n = lawCounts(data, run, allowedIds);
  // 접기·펴기 (12-08). 이번 주 법령에 △ 고객사 확인 전이 있으면 펼친 채로 시작한다 (놓치지 않게).
  const [opened, setOpen] = useState(n.wait > 0);
  const open = opened || forceOpen;
  return (
    <section style={{ marginTop: space.lg }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: space.sm }}>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          style={{ all: "unset", cursor: "pointer", fontSize: 17, fontWeight: 700 }}
        >
          {open ? "▾" : "▸"} {TEXT.laws} {n.inside}건{" "}
          {n.wait > 0 && <span style={{ color: color.warning }}>{TEXT.lawWaitCount(n.wait)} </span>}· {TEXT.reannounce} {n.allowed}/{n.out}
        </button>
        <HelpTip lines={[TEXT.lawHint, TEXT.reannounceHint]} />
      </div>
      {open && (
        <div style={{ display: "grid", gap: space.sm, marginTop: space.sm }}>
          {data.laws.length === 0 && <small style={{ color: color.muted }}>{TEXT.lawNone}</small>}
          {sortLaws(data.laws, run, data).map((l) => (
            <LawCard
              key={l.id}
              law={l}
              run={run}
              customers={data.customers}
              summary={summaries[l.id]}
              summarizing={summarizing}
              onChanged={onChanged}
              matches={lawRows(data, l.id)}
              target={data.lawTargets[l.id]}
              impact={lawImpact(data, l.id)}
              allowed={allowedIds.includes(l.id)}
              onAllowed={(ids) => {
                setAllowedIds(ids); // 보드의 메일로 [법령 n] 칩도 같이 바뀐다
                void onChanged(); // 바깥 카드의 "법령(메일로) n/전체" 숫자도 다시 센다
              }}
            />
          ))}
        </div>
      )}
    </section>
  );
}

/** "2026-12-09" → "12/9" (법령 카드 날짜, 12-08 B6) */
function md(d: string | null): string {
  if (!d) return TEXT.missing;
  const [, m, day] = d.slice(0, 10).split("-");
  return m && day ? `${Number(m)}/${Number(day)}` : d;
}

/** 법령 카드 (12-08: 관련·검토 필요 항목 카드와 같은 모양).
 *  머리줄: [법령|식약처 공지] 법령명 · 시행일 + 판정.  아래: 📢 공지 내용(요약 + 수정) | 🏢 고객사 판단(넣기·제외·추가).
 *  재안내 후보(기간 밖)는 머리줄만 보이고 ▸를 누르면 펼쳐진다. */
function LawCard({
  law: l,
  run,
  customers,
  summary,
  summarizing,
  onChanged,
  matches,
  target,
  impact,
  allowed,
  onAllowed,
}: {
  law: LawChange;
  run: Run;
  customers: CustomerSetting[];
  summary: AiSummary | undefined;
  summarizing: boolean;
  onChanged: () => Promise<void>;
  matches: LawMatchRow[];
  target: LawTarget | undefined;
  impact: { all: boolean; customers: number };
  allowed: boolean;
  onAllowed: (ids: string[]) => void;
}) {
  const inside = lawInPeriod(l, run);
  const st = lawState(matches, target);
  const waitTarget = st === "review_needed" && lawState(matches) === "relevant"; // 고객사는 확정, 대상 제품이 애매
  const toMail = lawToMail(l, run, st, allowed ? [l.id] : []);
  const [opened, setOpen] = useState(false);
  const open = inside || opened;
  const tone = toMail ? color.success : st === "review_needed" ? color.warning : color.border;
  const status = toMail
    ? { text: TEXT.lawIn, fg: color.success }
    : st === "review_needed"
      ? { text: waitTarget ? TEXT.lawWaitTarget : TEXT.lawWait, fg: color.warning }
      : st === "irrelevant"
        ? inside
          ? { text: TEXT.lawStaffOnly, fg: color.info, title: TEXT.lawStaffOnlyHint } // 12-09: 담당자용 요약에는 들어감
          : { text: TEXT.lawNoCustomer, fg: color.muted }
        : null; // 관련인데 재안내를 안 켠 지난 개정: [재안내] 버튼만
  const tip = [
    `${TEXT.promulgated} ${l.promulgated_at ?? TEXT.missing} · ${TEXT.effective} ${l.effective_at ?? TEXT.missing}`,
    ...(l.crosscheck_note ? [l.crosscheck_note] : []),
    inside ? TEXT.lawHint : TEXT.allowHint,
  ];
  return (
    <article
      style={{
        background: color.card,
        border: `1px solid ${color.border}`,
        borderLeft: `4px solid ${tone}`,
        borderRadius: 10,
        padding: `${space.sm}px ${space.md}px`,
        boxShadow: color.shadow,
        opacity: inside || open ? 1 : 0.85,
      }}
    >
      {/* 머리줄: 무엇인가 + 판정 */}
      <div style={{ display: "flex", alignItems: "center", gap: space.sm, flexWrap: "wrap" }}>
        {!inside && (
          <button type="button" aria-expanded={open} onClick={() => setOpen((v) => !v)} style={{ all: "unset", cursor: "pointer", color: color.muted }}>
            {open ? "▾" : "▸"}
          </button>
        )}
        <span style={{ fontSize: 12, fontWeight: 700, color: color.info, border: `1px solid ${color.info}`, borderRadius: 4, padding: "0 5px" }}>
          {TEXT.lawTag}
        </span>
        <span style={{ flex: 1, minWidth: 200, fontWeight: 700, wordBreak: "break-word" }}>
          {l.law_name ?? TEXT.missing} {l.change_type ?? ""}
          <small style={{ fontWeight: 400, color: color.muted }}>
            {" "}
            · {TEXT.promulgated} {md(l.promulgated_at)} · {TEXT.effective} {md(l.effective_at)}
          </small>{" "}
          <HelpTip lines={tip} />
        </span>
        {impact.customers > 0 && (
          <small title={TEXT.impactHint} style={{ color: color.muted, whiteSpace: "nowrap" }}>
            🏢 {impact.all ? `${TEXT.allFoods} · ` : ""}
            {TEXT.customersN(impact.customers)}
          </small>
        )}
        {status && <small style={{ fontWeight: 700, color: status.fg }} title={"title" in status ? status.title : undefined}>{status.text}</small>}
        {!inside && <AllowReannounce runId={run.id} lawId={l.id} on={allowed} onToggled={onAllowed} />}
      </div>
      {open && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 320px), 1fr))", gap: space.md, marginTop: space.sm }}>
          {/* 📢 공지 내용: 요약 + 요지 고치기 */}
          <section style={{ background: color.frame, borderRadius: 8, padding: space.sm }}>
            <div style={{ display: "flex", alignItems: "center", marginBottom: 4 }}>
              <strong style={{ fontSize: 13, flex: 1 }}>{TEXT.lawBody}</strong>
              {l.source_url && (
                <a href={l.source_url} target="_blank" rel="noreferrer" style={{ fontSize: 12 }}>
                  {TEXT.open}
                </a>
              )}
            </div>
            <AiSummaryBox
              compact
              summary={summary}
              staffText={l.final_summary}
              making={summarizing}
              original={[l.ai_summary, plainText(l.articles)].filter(Boolean).join("\n\n")}
              url={null}
            />
            <LawSummaryEdit law={l} current={l.final_summary ?? summary?.text ?? l.ai_summary ?? ""} onChanged={onChanged} />
            <LawTargetBox lawId={l.id} target={target} rows={matches} making={summarizing} hasCustomers={lawState(matches) !== "irrelevant"} onSaved={onChanged} />
          </section>
          {/* 🏢 고객사 판단: 넣기·제외·추가 */}
          <section style={{ border: `1px solid ${color.border}`, borderRadius: 8, padding: space.sm }}>
            <strong style={{ fontSize: 13, display: "block", marginBottom: 4 }}>{TEXT.lawCustomers}</strong>
            <LawCustomers runId={run.id} lawId={l.id} rows={matches} customers={customers} onSaved={onChanged} />
          </section>
        </div>
      )}
    </article>
  );
}

/** 기간 밖 법령 → [재안내] 토글 (12-04, 12-08 B6 한 단어로). 켜면 메일 탭 재안내 고르기 목록에 나온다(b1 law/reannounce.py). */
function AllowReannounce({ runId, lawId, on, onToggled }: { runId: number; lawId: string; on: boolean; onToggled: (ids: string[]) => void }) {
  const [busy, setBusy] = useState(false);
  const locked = useLocked(); // 마감한 주차는 잠금 (locked.ts)
  const off = busy || locked;
  const [err, setErr] = useState("");
  async function toggle() {
    setBusy(true);
    setErr("");
    try {
      onToggled((await setReannounceAllowed(runId, lawId, !on)).allowed_ids);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <span style={{ display: "inline-flex", gap: space.xs, alignItems: "center" }}>
      {err && <small style={{ color: color.danger }}>{err}</small>}
      <button
        type="button"
        aria-pressed={on}
        disabled={off}
        onClick={() => void toggle()}
        title={on ? TEXT.allowOff : TEXT.allowHint}
        style={{
          fontSize: 12,
          fontWeight: 700,
          padding: "2px 10px",
          borderRadius: 8,
          cursor: "pointer",
          border: `1px solid ${on ? color.success : color.border}`,
          background: on ? color.success : color.surface,
          color: on ? "#fff" : color.muted,
        }}
      >
        {busy ? TEXT.saving : on ? TEXT.allowOn : TEXT.allow}
      </button>
    </span>
  );
}

/** 판정별 항목 묶음과 메일로 넘어갈 법령 수 (카드 요약도 씀) */
export function reviewCounts(
  data: OneClickData,
  run: Run,
): { by: Record<Label, ItemRow[]>; lawsIn: number; lawsWait: number } {
  const by: Record<Label, ItemRow[]> = { relevant: [], review_needed: [], irrelevant: [] };
  for (const r of data.items) {
    // 12-09: 식약처 공지도 부적합·검사지시처럼 항목 카드로 (backend law/notices.py)
    // 12-09: 고객사로 묶음을 정한다. 한 카드가 관련·보내지 않음 두 곳에 보일 수 있다 (viewsOf)
    for (const v of viewsOf(r, data)) by[v.label].push(r);
  }
  const n = lawCounts(data, run, []);
  return {
    by,
    lawsIn: n.toMail,
    // 이번 주 법령인데 고객사가 △ 후보뿐: 메일 탭에서 말없이 빠지지 않게 잠근다 (backend result.py laws_unconfirmed)
    lawsWait: n.wait,
  };
}

/** ③ 보고서·메일 만들기. 검토 필요나 기간 안 확인 전 법령이 남아 있으면 잠근다 (backend result.py도 409). */
export function GoDrafts({ left, laws = 0 }: { left: number; laws?: number }) {
  if (left === 0 && laws === 0) {
    return (
      <Link href="/drafts/" className="primary" style={{ marginLeft: "auto", fontWeight: 700 }}>
        {TEXT.goDrafts}
      </Link>
    );
  }
  return (
    <span
      aria-disabled="true"
      title={TEXT.blocked(left, laws)}
      style={{
        marginLeft: "auto",
        fontWeight: 700,
        padding: "7px 16px",
        borderRadius: 10,
        border: `1px solid ${color.border}`,
        color: color.muted,
        background: color.surface,
        cursor: "not-allowed",
      }}
    >
      🔒 {TEXT.goDrafts}
    </span>
  );
}

export function ReviewBoard({
  data,
  run,
  onChanged,
  summaries,
  summarizing,
  bare = false,
}: {
  data: OneClickData;
  run: Run;
  onChanged: () => Promise<void>;
  summaries: Summaries;
  summarizing: boolean;
  bare?: boolean; // 팝업 안: 제목은 팝업이 보이고 바깥 상자 없음
}) {
  const more = { summaries, summarizing };
  const { by, lawsWait } = reviewCounts(data, run);
  const left = by.review_needed.length;
  // 재안내 허용 목록: 법령 묶음 제목과 메일로 [법령 n] 칩이 같이 쓴다
  const [allowedIds, setAllowedIds] = useState<string[]>([]);
  useEffect(() => {
    let alive = true;
    getReannounceAllowed(run.id)
      .then((r) => alive && setAllowedIds(r.allowed_ids))
      .catch(() => undefined); // 못 읽으면 모두 허용 전으로 보인다
    return () => {
      alive = false;
    };
  }, [run.id, data.laws]);
  // 메일로 칩 거르기 (12-08): 고른 종류만 아래 목록에 보인다. null = 전체
  const [kind, setKind] = useState<Kind | null>(null);
  const mailCount = (k: Kind) =>
    k === "law" ? lawCounts(data, run, allowedIds).mail : by.relevant.filter((r) => categoryOf(r) === k).length;
  const chips = KINDS.map((k) => ({ ...k, n: mailCount(k.key) })).filter((k) => k.n > 0);
  const only = (rows: ItemRow[]) => (kind === null ? rows : kind === "law" ? [] : rows.filter((r) => categoryOf(r) === kind));
  const pending = left + lawsWait;

  return (
    <div
      style={
        bare
          ? undefined
          : {
              marginTop: space.lg,
              padding: space.lg,
              background: color.background,
              border: `1px solid ${color.border}`,
              borderRadius: 16,
            }
      }
    >
      {!bare && (
        <>
          <small style={{ color: color.primary, fontWeight: 700 }}>{TEXT.step}</small>
          <h2 style={{ margin: "2px 0 4px", fontSize: 20 }}>{TEXT.title}</h2>
        </>
      )}
      {/* 요약 막대: 메일로 가는 종류별 칩(누르면 거르기) + 상태 + 다음 단계. 설명은 (?)에 */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: space.sm,
          flexWrap: "wrap",
          marginTop: bare ? 0 : space.sm,
          padding: `${space.sm}px ${space.md}px`,
          background: color.primarySoft,
          borderRadius: 10,
        }}
      >
        <strong>{TEXT.mail}</strong>
        {chips.length === 0 && <small style={{ color: color.muted }}>{TEXT.mailNone}</small>}
        {chips.map((c) => {
          const on = kind === c.key;
          return (
            <button
              key={c.key}
              type="button"
              aria-pressed={on}
              title={TEXT.chipHint}
              onClick={() => setKind(on ? null : c.key)}
              style={{
                padding: "2px 10px",
                borderRadius: 8,
                fontSize: 13,
                fontWeight: 700,
                cursor: "pointer",
                // 연한 초록 = 메일로 가는 것 (12-08). 고르면 진한 초록
                border: `1px solid ${color.success}55`,
                background: on ? color.success : `${color.success}14`,
                color: on ? "#fff" : color.success,
              }}
            >
              {c.name} {c.n}건
            </button>
          );
        })}
        <HelpTip lines={[TEXT.desc, ...(pending > 0 ? [TEXT.blocked(left, lawsWait)] : [])]} />
        {/* 다 정했으면 상태 글자 없이 버튼만. 남았을 때만 잠긴 버튼 바로 옆에 이유를 보인다 (12-08) */}
        {pending > 0 && (
          <small style={{ marginLeft: "auto", fontWeight: 700, color: color.warning }}>{TEXT.pending(pending)}</small>
        )}
        <GoDrafts left={left} laws={lawsWait} />
      </div>
      {kind !== null && (
        <small style={{ display: "block", marginTop: 4, color: color.primary }}>
          · {TEXT.filtering(KINDS.find((k) => k.key === kind)?.name ?? "")}{" "}
          <button type="button" onClick={() => setKind(null)} style={{ fontSize: 12 }}>
            ✕ {TEXT.clearFilter}
          </button>
        </small>
      )}

      {/* 칩으로 거르면: 법령은 법령 묶음만, 다른 종류는 그 종류 항목만 (빈 묶음은 숨김) */}
      {(kind === null || only(by.relevant).length > 0) && (
        <Section label="relevant" rows={only(by.relevant)} data={data} onChanged={onChanged} collapsed forceOpen={kind !== null} {...more} />
      )}
      {(kind === null || only(by.review_needed).length > 0) && (
        <Section label="review_needed" rows={only(by.review_needed)} data={data} onChanged={onChanged} collapsed forceOpen={kind !== null} {...more} />
      )}
      {(kind === null || kind === "law") && (
        <Laws
          data={data}
          run={run}
          onChanged={onChanged}
          allowedIds={allowedIds}
          setAllowedIds={setAllowedIds}
          forceOpen={kind === "law"}
          {...more}
        />
      )}
      {kind === null && <Section label="irrelevant" rows={by.irrelevant} data={data} onChanged={onChanged} collapsed {...more} />}
      <ToastHost />
    </div>
  );
}
