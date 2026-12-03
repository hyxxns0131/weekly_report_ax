// 고객사 이름 앞 표시 (LSH, /collect). [가상] = 시연용 가짜 고객사, [직접 등록] = 보고서용 고객사 등록에서 새로 만든 고객사.
// 계약 고객사에 덧붙인 등록은 그 계약 고객사로 합쳐지므로 표시하지 않는다(backend match/customers.py load_customers).
import type { CustomerSetting } from "../../../lib/types/b1";

export const TAG_VIRTUAL = "[가상]";
export const TAG_MANUAL = "[직접 등록]";

export function customerTags(c: Pick<CustomerSetting, "virtual" | "manual">): string {
  return [c.virtual ? TAG_VIRTUAL : "", c.manual ? TAG_MANUAL : ""].filter(Boolean).join(" ");
}

/** "[직접 등록] 이름 · 페르소나" */
export function customerLabel(c: CustomerSetting, withPersona = true): string {
  const tags = customerTags(c);
  const name = tags ? `${tags} ${c.display_name}` : c.display_name;
  return withPersona && c.persona ? `${name} · ${c.persona}` : name;
}
