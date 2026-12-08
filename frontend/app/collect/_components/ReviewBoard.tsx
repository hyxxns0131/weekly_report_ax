"use client";
// ② 확인·수정 보드 (LSH, /collect · 12-03 PR D). 항목을 판정별 세 묶음으로 나눈다.
//   ✔ 메일로 보낼 항목(관련) → △ 확인이 필요한 항목(검토 필요) → ✖ 무관(접힘)  + 📜 법령 개정
// 메일 탭(b2)은 최종 판정이 "관련"인 항목과 보고 기간 안에 시행된 법령만 받는다
// (backend b1_select/result.py). 위쪽 숫자가 그 건수다.
import Link from "next/link";
import { useEffect, useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { getLawMatches, getReannounceAllowed, saveLaw, setReannounceAllowed } from "../../../lib/api/b1/law";
import type { AiSummary, CustomerSetting, ItemRow, LawMatchRow, OneClickData } from "../../../lib/types/b1";
import { LawCustomers } from "./LawCustomers";
import { AiSummaryBox, plainText } from "./AiSummaryBox";
import type { Category, Label, LawChange, Run } from "../../../lib/types/core";
import { HelpTip } from "./HelpTip";
import { ReviewItem } from "./ReviewItem";
import { showToast, ToastHost } from "./Toast";
import { setLabel } from "../../../lib/api/b1/classify";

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
  left: (n: number, laws = 0) => [n ? `확인할 항목 ${n}건` : "", laws ? `법령 ${laws}건 확인 전` : ""].filter(Boolean).join(" · ") + " 남음",
  blocked: (n: number, laws = 0) =>
    [n ? `검토 필요 ${n}건을 ✔ 관련 또는 ✖ 무관으로 정하고` : "", laws ? `법령 ${laws}건을 [✔ 확인] 또는 [✏️ 수정]하면` : ""]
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
  lawHint: "최신 법령 = 보고 기간 안에 시행된 개정. [✔ 확인] 또는 [✏️ 수정]·저장한 것만 메일로 갑니다",
  reannounceHint: "재안내 a/b = 기간 밖 지난 개정 b건 중 [재안내 허용하기]한 수 (메일 탭 재안내에서 고를 수 있음)",
  lawIn: "✔ 메일로",
  lawWait: "△ 확인 전",
  allow: "재안내",
  allowOn: "재안내 ✔",
  allowOff: "누르면 재안내 허용을 취소합니다",
  allowHint: "기간 밖 지난 개정. [재안내]를 켜면 메일 탭 '법령 재안내' 고르기 목록에 나옵니다",
  lawNone: "이번 보고 기간 법령 개정 없음",
  effective: "시행",
  promulgated: "공포·고시",
  edit: "✏️ 수정",
  save: "저장",
  cancel: "취소",
  saving: "저장 중…",
  confirm: "✔ 확인",
  confirmed: "✔ 확인함",
  noSummary: "요지가 아직 없어요. [수정]에서 직접 써 주세요",
  numbersConfirm: (ns: string[]) =>
    `⚠ 이 요지에 원문에서 찾지 못한 숫자가 있어요: ${ns.join(", ")}
원문과 대조하지 않고 이대로 확인할까요? (고치려면 [취소] 후 [✏️ 수정])`,
  saved: "✔ 저장했어요 · 담당자 확인으로 바뀌었어요. 메일 탭에서 보고서 조립을 다시 누르면 반영돼요.",
  savedShort: "✔ 저장함",
  noticeTag: "식약처 공지",
  drop: "✖ 무관으로",
  dropHint: "이 공지를 보내지 않습니다. 아래 ✖ 무관 묶음에 카드로 옮겨지고, 거기서 [✔ 관련으로] 누르면 돌아옵니다",
  dropped: "공지를 무관으로 옮겼어요",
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

function categoryOf(r: ItemRow): Category {
  return r.selection ? (r.selection.final_category ?? r.selection.ai_category) : "other";
}

// 식약처 공지는 항목 카드가 아니라 📜 법령 묶음에 보인다 (12-08, backend law/notices.py).
// 무관으로 옮긴 공지만 ✖ 무관 묶음에 카드로 남는다.
const NOTICE_SOURCE = "mfds_notice";
const NOTICE_KIND = "식약처 공지";

function inLawSection(r: ItemRow, l: Label): boolean {
  return r.raw.source === NOTICE_SOURCE && l !== "irrelevant";
}

function lawInPeriod(law: LawChange, run: Run): boolean {
  const eff = law.effective_at;
  return eff === null || (run.period_start <= eff && eff <= run.period_end.slice(0, 10));
}

/** 메일 탭으로 가는 법령: 기간 안 + 담당자 확인(final_summary) (backend result.py와 같은 규칙, 12-03) */
function lawToMail(law: LawChange, run: Run): boolean {
  return lawInPeriod(law, run) && !!law.final_summary?.trim();
}

/** 법령 수 세기 (12-08): 메일로 가는 것 = 기간 안 [확인] + 기간 밖 [재안내 허용] (backend law/customers.py for_mail과 같음) */
export function lawCounts(
  laws: LawChange[],
  run: Run,
  allowedIds: string[],
): { inside: number; toMail: number; out: number; allowed: number; mail: number; total: number } {
  const out = laws.filter((l) => !lawInPeriod(l, run));
  const allowed = out.filter((l) => allowedIds.includes(l.id)).length;
  const toMail = laws.filter((l) => lawToMail(l, run)).length;
  return { inside: laws.length - out.length, toMail, out: out.length, allowed, mail: toMail + allowed, total: laws.length };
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

/** 법령 요지 고치기 (예전 /law 화면 LawDetail에서 옮김). final_summary로 저장, AI 값은 그대로 둔다. */
function LawSummaryEdit({
  law,
  current,
  numbers,
  inside,
  onChanged,
}: {
  law: LawChange;
  current: string;
  inside: boolean; // 보고 기간 밖 법령은 메일로 안 가므로 [확인]을 두지 않는다 (12-04 사용자 결정)
  numbers: string[]; // AI 요지에 있는데 원문에서 못 찾은 숫자 → [확인] 때 경고 (12-03 KHW 요청)
  onChanged: () => Promise<void>;
}) {
  const [text, setText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [saved, setSaved] = useState(false); // 저장 뒤 안내 (12-03 KHW 피드백)
  // 고친 요지 저장([저장]) 또는 지금 요지 그대로 확인([확인]). 둘 다 final_summary로 저장한다.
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
      <div style={{ display: "flex", gap: space.sm, alignItems: "center", flexWrap: "wrap" }}>
        <button
          type="button"
          onClick={() => {
            setSaved(false);
            setText(current);
          }}
          style={{ fontSize: 12 }}
        >
          {TEXT.edit}
        </button>
        {/* [확인]은 늘 [수정] 옆에. 고치지 않고 지금 보이는 요지를 그대로 담당자 확인으로 저장 (12-03 KHW 요청) */}
        {!inside ? null : law.final_summary?.trim() ? (
          <button type="button" disabled style={{ fontSize: 12 }}>
            {TEXT.confirmed}
          </button>
        ) : (
          <button
            type="button"
            className="primary"
            disabled={busy || !current.trim()}
            title={current.trim() ? undefined : TEXT.noSummary}
            onClick={() => {
              if (numbers.length > 0 && !window.confirm(TEXT.numbersConfirm(numbers))) return;
              void store(current);
            }}
            style={{ fontSize: 12 }}
          >
            {busy ? TEXT.saving : TEXT.confirm}
          </button>
        )}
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
    <div style={{ display: "grid", gap: space.xs }}>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={5} style={{ width: "100%", boxSizing: "border-box" }} />
      <small style={{ color: color.muted }}>{TEXT.editHint}</small>
      <div style={{ display: "flex", gap: space.sm, alignItems: "center" }}>
        <button type="button" className="primary" disabled={busy || !text.trim()} onClick={() => void store(text)}>
          {busy ? TEXT.saving : TEXT.save}
        </button>
        <button type="button" disabled={busy} onClick={() => setText(null)}>
          {TEXT.cancel}
        </button>
        {err && <small style={{ color: color.danger }}>{err}</small>}
      </div>
    </div>
  );
}

function Laws({
  laws,
  run,
  customers,
  summaries,
  summarizing,
  onChanged,
  allowedIds,
  setAllowedIds,
  forceOpen = false,
}: {
  laws: LawChange[];
  run: Run;
  customers: CustomerSetting[];
  summaries: Summaries;
  summarizing: boolean;
  onChanged: () => Promise<void>;
  allowedIds: string[]; // 재안내 허용 목록 (보드가 읽어 메일로 칩과 같이 쓴다)
  setAllowedIds: (ids: string[]) => void;
  forceOpen?: boolean;
}) {
  // 법령 → 관련 고객사 (12-07). 요지를 고치면 AI 후보가 바뀔 수 있어 법령 목록이 바뀔 때마다 다시 읽는다.
  const [lawMatches, setLawMatches] = useState<LawMatchRow[]>([]);
  useEffect(() => {
    let alive = true;
    getLawMatches(run.id)
      .then((r) => alive && setLawMatches(r))
      .catch(() => undefined); // 못 읽으면 고객사 칸이 비어 보인다
    return () => {
      alive = false;
    };
  }, [run.id, laws]);
  const savedLaw = (lawId: string, rows: LawMatchRow[]) =>
    setLawMatches((all) => [...all.filter((m) => m.item_id !== lawId), ...rows]);
  const n = lawCounts(laws, run, allowedIds);
  // 접기·펴기 (12-08). 기간 안인데 확인 전인 법령이 있으면 펼친 채로 시작한다 (놓치지 않게).
  const wait = n.inside - n.toMail;
  const [opened, setOpen] = useState(wait > 0);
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
          {wait > 0 && <span style={{ color: color.warning }}>{TEXT.lawWaitCount(wait)} </span>}· {TEXT.reannounce} {n.allowed}/{n.out}
        </button>
        <HelpTip lines={[TEXT.lawHint, TEXT.reannounceHint]} />
      </div>
      {open && (
      <div style={{ display: "grid", gap: space.xs, marginTop: space.sm }}>
        {laws.length === 0 && <small style={{ color: color.muted }}>{TEXT.lawNone}</small>}
        {laws.map((l) => (
          <LawCard
            key={l.id}
            law={l}
            run={run}
            customers={customers}
            summary={summaries[l.id]}
            summarizing={summarizing}
            onChanged={onChanged}
            matches={lawMatches.filter((m) => m.item_id === l.id)}
            onSavedCustomers={savedLaw}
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

/** 법령 카드 (12-08 B6 글자 줄이기).
 *  기간 안: 제목·시행일·상태 한 줄 → 요약(3줄까지)+[수정][확인] → 고객사 칩 한 줄.
 *  기간 밖: 제목 한 줄로 접고 [재안내] 토글만. ▸를 누르면 요약·고객사가 펼쳐진다.
 *  공포·고시일과 대조 메모는 (?) 말풍선에 둔다. */
function LawCard({
  law: l,
  run,
  customers,
  summary,
  summarizing,
  onChanged,
  matches,
  onSavedCustomers,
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
  onSavedCustomers: (lawId: string, rows: LawMatchRow[]) => void;
  allowed: boolean;
  onAllowed: (ids: string[]) => void;
}) {
  const inside = lawInPeriod(l, run);
  const toMail = lawToMail(l, run);
  const [opened, setOpen] = useState(false);
  const open = inside || opened;
  const tone = toMail ? color.success : inside ? color.warning : allowed ? color.success : color.border;
  const tip = [
    `${TEXT.promulgated} ${l.promulgated_at ?? TEXT.missing} · ${TEXT.effective} ${l.effective_at ?? TEXT.missing}`,
    ...(l.crosscheck_note ? [l.crosscheck_note] : []),
    inside ? TEXT.lawHint : TEXT.allowHint,
  ];
  return (
    <div
      style={{
        display: "grid",
        gap: space.xs,
        padding: `${space.xs}px ${space.md}px`,
        background: color.card,
        border: `1px solid ${color.border}`,
        borderLeft: `4px solid ${tone}`,
        borderRadius: 10,
      }}
    >
      <div style={{ display: "flex", gap: space.sm, alignItems: "center", flexWrap: "wrap" }}>
        {!inside && (
          <button type="button" aria-expanded={open} onClick={() => setOpen((v) => !v)} style={{ all: "unset", cursor: "pointer", color: color.muted }}>
            {open ? "▾" : "▸"}
          </button>
        )}
        <strong style={{ flex: 1, minWidth: 200, opacity: inside ? 1 : 0.75 }}>
          {l.kind === NOTICE_KIND && <span style={{ fontSize: 12, fontWeight: 700, color: color.info, border: `1px solid ${color.info}`, borderRadius: 4, padding: "0 5px", marginRight: 6 }}>{TEXT.noticeTag}</span>}
          {l.law_name ?? TEXT.missing} {l.change_type ?? ""}
          <small style={{ fontWeight: 400, color: color.muted }}>
            {" "}
            · {TEXT.effective} {md(l.effective_at)}
          </small>{" "}
          <HelpTip lines={tip} />
        </strong>
        {l.kind === NOTICE_KIND && <DropNotice id={l.id} onChanged={onChanged} />}
        {inside ? (
          <small style={{ fontWeight: 700, color: toMail ? color.success : color.warning }}>{toMail ? TEXT.lawIn : TEXT.lawWait}</small>
        ) : (
          <AllowReannounce runId={run.id} lawId={l.id} on={allowed} onToggled={onAllowed} />
        )}
      </div>
      {open && (
        <>
          <div style={{ display: "flex", gap: space.sm, alignItems: "flex-start", flexWrap: "wrap", opacity: inside ? 1 : 0.85 }}>
            <div style={{ flex: 1, minWidth: 240 }}>
              <AiSummaryBox
                compact
                summary={summary}
                staffText={l.final_summary}
                making={summarizing}
                original={[l.ai_summary, plainText(l.articles)].filter(Boolean).join("\n\n")}
                url={l.source_url}
              />
            </div>
            <LawSummaryEdit
              law={l}
              current={l.final_summary ?? summary?.text ?? l.ai_summary ?? ""}
              numbers={summary?.unverified_numbers ?? []}
              inside={inside}
              onChanged={onChanged}
            />
          </div>
          <LawCustomers runId={run.id} lawId={l.id} rows={matches} customers={customers} onSaved={onSavedCustomers} />
        </>
      )}
    </div>
  );
}

/** 식약처 공지 → [✖ 무관으로] (12-08). 원문 항목 선별을 무관으로 바꾸면 법령 묶음에서 빠지고 ✖ 무관 묶음에 카드로 간다. */
function DropNotice({ id, onChanged }: { id: string; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      disabled={busy}
      title={TEXT.dropHint}
      onClick={async () => {
        setBusy(true);
        try {
          await setLabel(id, "irrelevant");
          await onChanged();
          showToast(TEXT.dropped, async () => {
            await setLabel(id, "relevant");
            await onChanged();
          });
        } finally {
          setBusy(false);
        }
      }}
      style={{ fontSize: 12, padding: "2px 10px", fontWeight: 700, color: color.muted, border: `1px solid ${color.border}`, borderRadius: 8, background: color.surface }}
    >
      {TEXT.drop}
    </button>
  );
}

/** 기간 밖 법령 → [재안내] 토글 (12-04, 12-08 B6 한 단어로). 켜면 메일 탭 재안내 고르기 목록에 나온다(b1 law/reannounce.py). */
function AllowReannounce({ runId, lawId, on, onToggled }: { runId: number; lawId: string; on: boolean; onToggled: (ids: string[]) => void }) {
  const [busy, setBusy] = useState(false);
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
        disabled={busy}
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
    const l = labelOf(r);
    if (l && !inLawSection(r, l)) by[l].push(r);
  }
  return {
    by,
    lawsIn: data.laws.filter((l) => lawToMail(l, run)).length,
    // 기간 안인데 확인 전: 메일 탭에서 말없이 빠지지 않게 잠근다 (backend result.py laws_unconfirmed, 12-03 KHW 요청)
    lawsWait: data.laws.filter((l) => lawInPeriod(l, run) && !lawToMail(l, run)).length,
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
    k === "law" ? lawCounts(data.laws, run, allowedIds).mail : by.relevant.filter((r) => categoryOf(r) === k).length;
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
          laws={data.laws}
          run={run}
          customers={data.customers}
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
