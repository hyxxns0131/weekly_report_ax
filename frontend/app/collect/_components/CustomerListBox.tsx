// 자료 선별 오른쪽 칸: 우리 고객사 목록 (LSH, /collect, 12-10 사용자 요청 · A안).
// 한 줄 = 이름 · 종류 · 이번 주 건수 · [수정]. 이름을 누르면 그 고객사 소식(고객사별 요약)이 팝업으로 열린다.
// [+ 추가]·[수정]은 작은 팝업으로 연다(칸 안에서 펼치지 않는다, 화면이 덜 어지럽게).
// 고객사 설정은 주차와 상관없어서 마감한 주차에도 잠그지 않는다.
// [수정]: 키워드 표 편집(KeywordTableEdit). 드라이브 원본은 그대로 두고 더한 것·뺀 것만 기록한다(지금 규칙).
import Link from "next/link";
import { useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { addManualCustomer } from "../../../lib/api/b1/settings";
import type { CustomerSetting } from "../../../lib/types/b1";
import { CUSTOMER_PARAM } from "./CustomerPopup";
import { DriveStatusBox } from "./DriveStatusBox";
import { SearchBox, usePaged } from "./customerSearch";
import { HelpTip } from "./HelpTip";
import { KeywordTableEdit } from "./KeywordTableEdit";
import { Modal } from "./Modal";

const TEXT = {
  title: (n: number) => `고객사 ${n}곳`,
  help: [
    "매칭에 쓰는 고객사와 키워드입니다. 이름을 누르면 이번 주 그 고객사 소식이 열립니다.",
    "키워드를 고치거나 고객사를 더하면 이번 주 판단에 바로 반영됩니다.",
    "계약 고객사 원본은 구글 드라이브(5분마다 새로 읽음). [수정]해도 원본 파일은 그대로 두고 더한 것·뺀 것만 기록합니다.",
    "🆕 = 드라이브 원본에 새 키워드가 생긴 고객사 (판단에는 이미 씀, [수정]에서 확인).",
    "해외 제조사 고치기·삭제는 아래 [해외 제조사 · 삭제]에서 합니다.",
  ],
  add: "+ 추가",
  newTitle: "➕ 새 고객사",
  name: "고객사 이름",
  namePh: "예) G사",
  words: "키워드",
  wordsPh: "예) 주류(과실주, 위스키)\n영국: 스카치위스키",
  wordsHint: "쉼표·줄바꿈으로 여러 개. 원산지가 다르면 '영국: 위스키'처럼 줄 앞에",
  more: "▸ 자세히 (원산지·해외 제조사, 선택)",
  less: "▾ 간단히",
  origins: "원산지 (비우면 전 국가)",
  originsPh: "예) 중국, 태국",
  makers: "해외 제조사",
  makersPh: "한 줄에 하나",
  cancel: "취소",
  save: "등록",
  saving: "등록하는 중…",
  exists: "이미 있는 고객사예요. 목록에서 그 고객사의 [수정]을 눌러 주세요.",
  saved: (name: string) => `✔ ${name} 등록`,
  edit: "키워드",
  editTitle: (name: string) => `✏️ ${name} 키워드`,
  kind: { contract: "계약", manual: "직접", virtual: "가상" },
  manualNote: "직접 등록한 고객사 · 이 PC와 드라이브 고객사 폴더에 저장",
  driveNote: "원본은 구글 드라이브 · 고쳐도 원본 파일은 그대로 두고 더한 것·뺀 것만 기록",
  sure: (n: number) => `관련 ${n}건`,
  maybe: (n: number) => `검토 필요 ${n}건`,
  none: "─",
  countTip: "이번 주 이 고객사와 연결된 항목 수 (관련 · 검토 필요)",
  full: "해외 제조사 · 삭제 ›",
  newBase: (n: number) => `구글 드라이브 원본에 새 키워드 ${n}개 · [수정]에서 확인`,
  empty: "고객사가 없습니다. [+ 추가]로 넣거나 구글 드라이브 고객사 폴더를 연결해 주세요.",
};

/** 이번 주 고객사별 건수 (page가 countByCustomer로 만든다). null = 아직 수집 전 */
export type WeekCounts = Record<string, { sure: number; maybe: number }> | null;

/** 쉼표·줄바꿈으로 나눈 목록 */
function list(text: string): string[] {
  return text
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function Kind({ c }: { c: CustomerSetting }) {
  const [text, fg] = c.virtual ? [TEXT.kind.virtual, color.muted] : c.manual ? [TEXT.kind.manual, color.info] : [TEXT.kind.contract, color.success];
  return (
    <small style={{ flex: "0 0 auto", padding: "0 5px", borderRadius: 6, border: `1px solid ${fg}55`, color: fg, fontSize: 11, fontWeight: 700 }}>{text}</small>
  );
}

type Form = { name: string; words: string; origins: string; makers: string };
const EMPTY: Form = { name: "", words: "", origins: "", makers: "" };

function AddForm({ customers, onDone, onCancel }: { customers: CustomerSetting[]; onDone: (name: string) => void; onCancel: () => void }) {
  const [form, setForm] = useState<Form>(EMPTY);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const name = form.name.trim();
  const exists = name !== "" && customers.some((c) => c.display_name.trim() === name);
  const ready = name !== "" && !exists && (form.words.trim() !== "" || list(form.makers).length > 0);
  const set = (k: keyof Form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submit() {
    setBusy(true);
    setErr("");
    try {
      await addManualCustomer({
        display_name: name,
        // 키워드 글은 통째로 보낸다: 서버가 "주류(과실주, 위스키)" 묶음·"영국: 위스키" 줄을 나눈다
        products: form.words.trim(),
        base_id: null,
        domain: null,
        food_types: [],
        origins: list(form.origins),
        makers: list(form.makers),
        words: [],
      });
      onDone(name);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "오류");
    } finally {
      setBusy(false);
    }
  }

  const box = { width: "100%", boxSizing: "border-box" } as const;
  return (
    <div style={{ display: "grid", gap: space.xs, maxWidth: 520 }}>
      <label>
        <small>{TEXT.name}</small>
        <input value={form.name} onChange={set("name")} placeholder={TEXT.namePh} aria-invalid={exists} style={box} autoFocus />
      </label>
      {exists && <small style={{ color: color.warning }}>{TEXT.exists}</small>}
      <label>
        <small>{TEXT.words}</small>
        <textarea value={form.words} onChange={set("words")} placeholder={TEXT.wordsPh} rows={3} style={box} />
      </label>
      <small style={{ color: color.muted }}>{TEXT.wordsHint}</small>
      <button type="button" onClick={() => setMore((v) => !v)} style={{ all: "unset", cursor: "pointer", fontSize: 13, color: color.primary }}>
        {more ? TEXT.less : TEXT.more}
      </button>
      {more && (
        <>
          <label>
            <small>{TEXT.origins}</small>
            <input value={form.origins} onChange={set("origins")} placeholder={TEXT.originsPh} style={box} />
          </label>
          <label>
            <small>{TEXT.makers}</small>
            <textarea value={form.makers} onChange={set("makers")} placeholder={TEXT.makersPh} rows={2} style={box} />
          </label>
        </>
      )}
      {err && (
        <small role="alert" style={{ color: color.danger, fontWeight: 700 }}>
          ✖ {err}
        </small>
      )}
      <div style={{ display: "flex", gap: space.xs, justifyContent: "flex-end" }}>
        <button type="button" onClick={onCancel} disabled={busy}>
          {TEXT.cancel}
        </button>
        <button type="button" className="primary" onClick={() => void submit()} disabled={busy || !ready}>
          {busy ? TEXT.saving : TEXT.save}
        </button>
      </div>
    </div>
  );
}

function Count({ n }: { n: { sure: number; maybe: number } | undefined }) {
  if (!n || n.sure + n.maybe === 0) return <small style={{ color: color.muted }}>{TEXT.none}</small>;
  // 둘 다 있으면 두 줄로 (칸이 좁아 이름이 가려지지 않게)
  return (
    <small title={TEXT.countTip} style={{ display: "grid", justifyItems: "end", lineHeight: 1.25, fontWeight: 700, whiteSpace: "nowrap" }}>
      {n.sure > 0 && <span style={{ color: color.success }}>{TEXT.sure(n.sure)}</span>}
      {n.maybe > 0 && <span style={{ color: color.warning }}>{TEXT.maybe(n.maybe)}</span>}
    </small>
  );
}

export function CustomerListBox({
  customers,
  counts,
  onChanged,
  onPick,
}: {
  customers: CustomerSetting[];
  counts: WeekCounts;
  onChanged: () => void;
  onPick: (customerId: string) => void; // 이름 누름 → 그 고객사 이번 주 소식
}) {
  const [query, setQuery] = useState("");
  const [adding, setAdding] = useState(false);
  const [editId, setEditId] = useState(""); // [수정] 누른 고객사. 저장 뒤 새로 읽은 값을 보이게 ID로 찾는다
  const editing = customers.find((c) => c.customer_id === editId) ?? null;
  const [msg, setMsg] = useState("");
  // 이번 주 소식이 있는 고객사가 위로 (관련 많은 순 → 검토 필요 많은 순)
  const total = (c: CustomerSetting) => {
    const n = counts?.[c.customer_id];
    return n ? n.sure * 1000 + n.maybe : 0;
  };
  const sorted = counts ? [...customers].sort((a, b) => total(b) - total(a)) : customers;
  const paged = usePaged(sorted, query);

  return (
    <section
      style={{
        display: "flex",
        flexDirection: "column",
        gap: space.sm,
        padding: space.md,
        background: color.card,
        border: `1px solid ${color.border}`,
        borderRadius: 12,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: space.xs }}>
        <strong style={{ fontSize: 16 }}>👥 {TEXT.title(customers.length)}</strong>
        <HelpTip lines={TEXT.help} />
        <button type="button" className="primary" onClick={() => { setAdding(true); setMsg(""); }} style={{ marginLeft: "auto", whiteSpace: "nowrap" }}>
          {TEXT.add}
        </button>
      </div>
      <DriveStatusBox watch={customers} onChanged={onChanged} />
      <SearchBox value={query} onChange={setQuery} />
      {msg && <small style={{ color: color.success, fontWeight: 700 }}>{msg}</small>}
      {customers.length === 0 ? (
        <small style={{ color: color.muted }}>{TEXT.empty}</small>
      ) : (
        <div>
          {paged.shown.map((c) => (
            <div key={c.customer_id} style={{ display: "flex", gap: space.xs, alignItems: "center", borderTop: `1px dashed ${color.border}`, padding: "6px 0" }}>
              <button
                type="button"
                onClick={() => onPick(c.customer_id)}
                disabled={!counts}
                style={{ all: "unset", cursor: counts ? "pointer" : "default", flex: "0 1 auto", minWidth: 0, fontWeight: 700, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
              >
                {c.display_name}
              </button>
              {/* 12-10: 종류 배지는 이름 바로 옆, 이번 주 건수는 [수정] 바로 왼쪽 */}
              <Kind c={c} />
              {c.new_base?.length ? (
                <small title={TEXT.newBase(c.new_base.length)} style={{ flex: "0 0 auto" }}>
                  🆕
                </small>
              ) : null}
              <span style={{ flex: 1 }} />
              {counts && <Count n={counts[c.customer_id]} />}
              <button type="button" onClick={() => setEditId(c.customer_id)} style={{ flex: "0 0 auto", fontSize: 12, padding: "2px 8px" }}>
                {TEXT.edit}
              </button>
            </div>
          ))}
          {paged.pager}
        </div>
      )}
      <Link href={`/collect/?${CUSTOMER_PARAM}=1`} scroll={false} style={{ alignSelf: "flex-end", fontSize: 12, color: color.muted }}>
        {TEXT.full}
      </Link>

      {adding && (
        <Modal title={TEXT.newTitle} onClose={() => setAdding(false)}>
          <AddForm
            customers={customers}
            onCancel={() => setAdding(false)}
            onDone={(name) => {
              setAdding(false);
              setMsg(TEXT.saved(name));
              onChanged();
            }}
          />
        </Modal>
      )}
      {editing && (
        <Modal title={TEXT.editTitle(editing.display_name)} onClose={() => setEditId("")}>
          <KeywordTableEdit customer={editing} onSaved={onChanged} />
          <small style={{ color: color.muted }}>{editing.manual ? TEXT.manualNote : TEXT.driveNote}</small>
        </Modal>
      )}
    </section>
  );
}
