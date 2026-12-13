"use client";
// 전체 키워드 탭 [키워드 보기] → [수정] (LSH, B1-15 · 12-09 사용자 요청).
// 고객사 키워드(식품유형)와 원산지를 줄마다 고치고, 줄을 더하거나 지운다. 원산지 빈칸 = 전 국가.
// 저장하면 보고서용 고객사 등록으로 저장된다 → 등록/수정 탭과 같은 내용 (어느 쪽에서 고쳐도 같이 바뀜).
// 계약 고객사는 드라이브 원본 파일을 고치지 않고 "추가"와 "제외"만 기록한다:
// 판단 키워드 = (원본 − 제외) + 추가. 원본에 새 키워드가 생기면 바로 판단에 쓰고 알린다 (12-09 결정 A).
import { useState } from "react";
import { type Column, Table } from "../../../components/ui/Table";
import { color, space } from "../../../components/ui/tokens";
import { ackBaseKeywords, resetCustomerKeywords, saveCustomerKeywords } from "../../../lib/api/b1/settings";
import type { CustomerSetting } from "../../../lib/types/b1";

type Kw = CustomerSetting["keywords"][number];
type Row = { key: number; food_type: string; origin_country: string; group: string | null };

const UNKNOWN_PREFIX = "알 수 없는 나라 이름: "; // backend manual_customers.UNKNOWN_PREFIX와 같은 글

/** 서버 오류 글에서 모르는 나라 이름을 꺼낸다 (그 칸을 빨갛게 표시) */
export function unknownCountries(err: string | null | undefined): string[] {
  if (!err?.startsWith(UNKNOWN_PREFIX)) return [];
  return err.slice(UNKNOWN_PREFIX.length).split(".")[0].split(",").map((s) => s.trim()).filter(Boolean);
}

const TEXT = {
  origin: "원산지",
  food: "식품유형·키워드",
  group: "상위 품목",
  kind: "구분",
  fromBase: "원본",
  added: "추가",
  allCountries: "전 국가",
  edit: "수정",
  save: "저장",
  saving: "저장 중…",
  cancel: "취소",
  add: "+ 줄 추가",
  remove: "삭제",
  confirmCancel: "고친 내용을 버릴까요?",
  edited: "원본에서 바뀜",
  editedHint: "드라이브 원본 키워드에 담당자가 더하거나 뺀 고객사입니다. 원본 파일은 그대로입니다.",
  excluded: "판단에서 뺀 원본 키워드",
  reset: "원본으로 되돌리기",
  confirmReset: "더한 키워드와 뺀 원본 키워드를 모두 지우고 드라이브 원본 키워드로 되돌릴까요?",
  saveHint: "저장하면 등록/수정 탭과 이번 주 고객사 판단에 바로 반영됩니다.",
  newBase: (n: number) => `🆕 원본(드라이브)에 새 키워드 ${n}개`,
  newBaseHint: "새 키워드는 이미 판단에 쓰고 있습니다. 이 고객사와 맞지 않으면 [제외]를 누르세요.",
  ack: "확인",
  excludeOne: "제외",
  foodPh: "예: 위스키",
  originPh: "비우면 전 국가",
  failed: "저장하지 못했습니다",
};

let seq = 0;
const toRow = (k: Kw): Row => ({ key: seq++, food_type: k.food_type, origin_country: k.origin_country ?? "", group: k.group });
const same = (a: Kw, b: Kw) => a.food_type === b.food_type && (a.origin_country ?? null) === (b.origin_country ?? null);
const kwText = (k: Kw) => (k.origin_country ? `${k.origin_country} ${k.food_type}` : k.food_type);
const plain = (rs: Row[]) => JSON.stringify(rs.map((r) => [r.food_type, r.origin_country, r.group]));

export function KeywordTableEdit({ customer, onSaved }: { customer: CustomerSetting; onSaved: () => void }) {
  const [rows, setRows] = useState<Row[] | null>(null); // null = 보기
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const contracted = !customer.manual;
  const added = customer.added ?? [];
  const excluded = customer.excluded ?? [];
  const fresh = customer.new_base ?? [];
  const hasGroup = customer.keywords.some((k) => k.group);
  const bad = unknownCountries(err);

  async function act(job: () => Promise<unknown>, after?: () => void) {
    setBusy(true);
    setErr("");
    try {
      await job();
      after?.();
      onSaved();
    } catch (e) {
      setErr(e instanceof Error ? e.message : TEXT.failed);
    } finally {
      setBusy(false);
    }
  }

  const errorBox = err && (
    <div role="alert" style={{ color: color.danger, fontWeight: 700, border: `1px solid ${color.danger}`, borderRadius: 6, padding: "4px 8px" }}>
      ✖ {err}
    </div>
  );

  if (rows === null) {
    const columns: Column<Kw>[] = [
      { key: "o", header: TEXT.origin, render: (k) => k.origin_country ?? TEXT.allCountries },
      { key: "f", header: TEXT.food, render: (k) => k.food_type },
      ...(hasGroup ? [{ key: "g", header: TEXT.group, render: (k: Kw) => k.group ?? "—" }] : []),
      ...(contracted && customer.keywords_edited
        ? [
            {
              key: "k",
              header: TEXT.kind,
              render: (k: Kw) => (added.some((a) => same(a, k)) ? <b style={{ color: color.primary }}>{TEXT.added}</b> : TEXT.fromBase),
            },
          ]
        : []),
    ];
    return (
      <div style={{ display: "grid", gap: space.xs }}>
        {fresh.length > 0 && (
          <div style={{ border: `1px solid ${color.warning}`, borderRadius: 6, padding: "6px 8px" }}>
            <strong style={{ color: color.warning }}>{TEXT.newBase(fresh.length)}</strong>
            <small style={{ display: "block", color: color.muted }}>{TEXT.newBaseHint}</small>
            <div style={{ display: "flex", gap: space.xs, flexWrap: "wrap", alignItems: "center", marginTop: 4 }}>
              {fresh.map((k) => (
                <span key={kwText(k)} style={{ border: `1px solid ${color.border}`, borderRadius: 12, padding: "0 4px 0 8px", fontSize: 12 }}>
                  {kwText(k)}{" "}
                  <button type="button" disabled={busy} onClick={() => void act(() => ackBaseKeywords(customer.customer_id, [k]))} style={{ fontSize: 11 }}>
                    ✖ {TEXT.excludeOne}
                  </button>
                </span>
              ))}
              <button type="button" className="primary" disabled={busy} onClick={() => void act(() => ackBaseKeywords(customer.customer_id, []))} style={{ fontSize: 12 }}>
                {TEXT.ack}
              </button>
            </div>
          </div>
        )}
        <Table columns={columns} rows={customer.keywords} rowKey={(k) => `${k.origin_country}-${k.food_type}`} />
        {contracted && excluded.length > 0 && (
          <small style={{ color: color.muted }}>
            {TEXT.excluded}: <s>{excluded.map(kwText).join(", ")}</s>
          </small>
        )}
        <div style={{ display: "flex", gap: space.sm, alignItems: "center", flexWrap: "wrap" }}>
          <button type="button" disabled={busy} onClick={() => setRows(customer.keywords.map(toRow))} style={{ fontSize: 12 }}>
            {TEXT.edit}
          </button>
          {contracted && customer.keywords_edited && (
            <>
              <small style={{ color: color.warning }} title={TEXT.editedHint}>
                ✎ {TEXT.edited}
              </small>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(TEXT.confirmReset)) void act(() => resetCustomerKeywords(customer.customer_id));
                }}
                style={{ fontSize: 12 }}
              >
                ↺ {TEXT.reset}
              </button>
            </>
          )}
        </div>
        {errorBox}
      </div>
    );
  }

  const set = (key: number, patch: Partial<Row>) => setRows(rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  const save = () =>
    act(
      () =>
        saveCustomerKeywords(
          customer.customer_id,
          rows.filter((r) => r.food_type.trim()).map((r) => ({ food_type: r.food_type.trim(), origin_country: r.origin_country.trim() || null, group: r.group })),
        ),
      () => setRows(null),
    );
  const cancel = () => {
    if (plain(rows) === plain(customer.keywords.map(toRow)) || window.confirm(TEXT.confirmCancel)) {
      setRows(null);
      setErr("");
    }
  };

  return (
    <div style={{ display: "grid", gap: space.xs }}>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr auto", gap: space.xs, alignItems: "center", fontSize: 12, fontWeight: 700 }}>
        <span>{TEXT.origin}</span>
        <span>{TEXT.food}</span>
        <span />
      </div>
      {rows.map((r) => {
        const wrong = r.origin_country.trim() !== "" && bad.includes(r.origin_country.trim());
        return (
          <div key={r.key} style={{ display: "grid", gridTemplateColumns: "1fr 1fr auto", gap: space.xs, alignItems: "center" }}>
            <input
              value={r.origin_country}
              onChange={(e) => set(r.key, { origin_country: e.target.value })}
              placeholder={TEXT.originPh}
              aria-label={TEXT.origin}
              aria-invalid={wrong}
              style={wrong ? { borderColor: color.danger, outlineColor: color.danger, color: color.danger } : undefined}
            />
            <input value={r.food_type} onChange={(e) => set(r.key, { food_type: e.target.value })} placeholder={TEXT.foodPh} aria-label={TEXT.food} />
            <button type="button" disabled={busy} onClick={() => setRows(rows.filter((x) => x.key !== r.key))} style={{ fontSize: 12 }}>
              {TEXT.remove}
            </button>
          </div>
        );
      })}
      <div style={{ display: "flex", gap: space.sm, alignItems: "center", flexWrap: "wrap" }}>
        <button type="button" disabled={busy} onClick={() => setRows([...rows, { key: seq++, food_type: "", origin_country: "", group: null }])} style={{ fontSize: 12 }}>
          {TEXT.add}
        </button>
        <span style={{ flex: 1 }} />
        <button type="button" className="primary" disabled={busy} onClick={() => void save()}>
          {busy ? TEXT.saving : TEXT.save}
        </button>
        <button type="button" disabled={busy} onClick={cancel}>
          {TEXT.cancel}
        </button>
      </div>
      <small style={{ color: color.muted }}>{TEXT.saveHint}</small>
      {errorBox}
    </div>
  );
}
