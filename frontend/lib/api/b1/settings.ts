// B1-15 설정 화면 API (LSH)
import { apiFetch } from "../client";
import type { CustomerSetting, CustomerStoreStatus, ManualCustomerInput, SourceSetting } from "../../types/b1";

export const getSources = () => apiFetch<SourceSetting[]>("/b1/settings/sources");

export const saveSources = (rows: SourceSetting[]) =>
  apiFetch<SourceSetting[]>("/b1/settings/sources", { method: "PUT", body: JSON.stringify(rows) });

export const getCustomers = () => apiFetch<CustomerSetting[]>("/b1/settings/customers");

const MANUAL = "/b1/settings/customers/manual";

export const getManualCustomers = () => apiFetch<CustomerSetting[]>(MANUAL);

export const getManualStatus = () => apiFetch<CustomerStoreStatus>(`${MANUAL}/status`);

/** [다시 올리기]: 대기 중이면 드라이브에 올리고, 아니면 드라이브에서 다시 읽는다 */
export const syncManualCustomers = () => apiFetch<CustomerStoreStatus>(`${MANUAL}/sync`, { method: "POST" });

/** [키워드 추가] 팝업: 그 고객사 등록에 키워드를 더한다 (없으면 새로 만든다) */
export const addCustomerWords = (body: ManualCustomerInput) =>
  apiFetch<CustomerSetting>(`${MANUAL}/words`, { method: "POST", body: JSON.stringify(body) });

export const addManualCustomer =(body: ManualCustomerInput) =>
  apiFetch<CustomerSetting>(MANUAL, { method: "POST", body: JSON.stringify(body) });

export const updateManualCustomer = (id: string, body: ManualCustomerInput) =>
  apiFetch<CustomerSetting>(`${MANUAL}/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(body) });

export const deleteManualCustomer = (id: string) =>
  apiFetch<void>(`${MANUAL}/${encodeURIComponent(id)}`, { method: "DELETE" });
