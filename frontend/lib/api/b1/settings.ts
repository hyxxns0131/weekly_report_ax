// B1-15 설정 화면 API (LSH)
import { apiFetch } from "../client";
import type { CustomerSetting, ManualCustomerInput, SourceSetting } from "../../types/b1";

export const getSources = () => apiFetch<SourceSetting[]>("/b1/settings/sources");

export const saveSources = (rows: SourceSetting[]) =>
  apiFetch<SourceSetting[]>("/b1/settings/sources", { method: "PUT", body: JSON.stringify(rows) });

export const getCustomers = () => apiFetch<CustomerSetting[]>("/b1/settings/customers");

const MANUAL = "/b1/settings/customers/manual";

export const getManualCustomers = () => apiFetch<CustomerSetting[]>(MANUAL);

export const addManualCustomer = (body: ManualCustomerInput) =>
  apiFetch<CustomerSetting>(MANUAL, { method: "POST", body: JSON.stringify(body) });

export const updateManualCustomer = (id: string, body: ManualCustomerInput) =>
  apiFetch<CustomerSetting>(`${MANUAL}/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(body) });

export const deleteManualCustomer = (id: string) =>
  apiFetch<void>(`${MANUAL}/${encodeURIComponent(id)}`, { method: "DELETE" });
