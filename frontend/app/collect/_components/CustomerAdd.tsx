"use client";
// [+ 추가 ▾] 고객사 고르기 (LSH, /collect · 12-08 B5). 항목 카드(ReviewItem)·법령 카드(LawCustomers) 공용.
// 이름만 보이고, 직접 등록한 고객사는 파란 글씨, 시연용 [가상] 고객사는 회색 글씨로 나눈다.
// "전체 (n곳)"은 모든 고객사에 알릴 공지용. 가상 고객사를 뺀 사유는 말풍선(title)에 둔다.
import { color, space } from "../../../components/ui/tokens";
import type { CustomerSetting } from "../../../lib/types/b1";

export const ALL = "__all__"; // "전체" 값 (고객사 ID와 겹치지 않는 값)

const TEXT = {
  add: "+ 고객사 추가",
  all: (n: number) => `전체 (${n}곳)`,
  allHint: (n: number, skipped: number) =>
    `아직 ✔ 관련이 아닌 고객사 ${n}곳을 모두 관련으로 넣습니다${skipped ? ` (실제 고객사가 있어 가상 ${skipped}곳은 뺍니다)` : ""}`,
  legend: "파란 글씨 = 직접 등록한 고객사 · 회색 = 가상(시연용)",
};

export function CustomerAdd({
  addable,
  toAll,
  skipped,
  disabled,
  onPick,
}: {
  addable: CustomerSetting[]; // 아직 이 카드에 없는 고객사
  toAll: CustomerSetting[]; // "전체"로 넣을 고객사
  skipped: number; // 전체에서 뺀 가상 고객사 수
  disabled: boolean;
  onPick: (id: string) => void; // 고객사 ID 또는 ALL
}) {
  if (addable.length === 0 && toAll.length === 0) return null;
  const tone = (c: CustomerSetting) => (c.manual ? color.primary : c.virtual ? color.muted : color.text);
  return (
    <select
      aria-label={TEXT.add}
      title={TEXT.legend}
      disabled={disabled}
      value=""
      onChange={(ev) => ev.target.value && onPick(ev.target.value)}
      style={{ marginTop: space.xs, maxWidth: "100%" }}
    >
      <option value="">{TEXT.add}</option>
      {toAll.length > 0 && (
        <option value={ALL} title={TEXT.allHint(toAll.length, skipped)}>
          {TEXT.all(toAll.length)}
        </option>
      )}
      {addable.map((c) => (
        <option key={c.customer_id} value={c.customer_id} style={{ color: tone(c), fontWeight: c.manual ? 700 : 400 }}>
          {c.display_name}
        </option>
      ))}
    </select>
  );
}
