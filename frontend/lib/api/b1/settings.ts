// B1-15 설정 화면 API (LSH)
import { apiFetch } from "../client";
import type {
  CustomerReloadResult,
  CustomerSetting,
  CustomerStoreStatus,
  ManualCustomerInput,
  SourceSetting,
} from "../../types/b1";

export const getSources = () => apiFetch<SourceSetting[]>("/b1/settings/sources");

export const saveSources = (rows: SourceSetting[]) =>
  apiFetch<SourceSetting[]>("/b1/settings/sources", { method: "PUT", body: JSON.stringify(rows) });

export const getCustomers = () => apiFetch<CustomerSetting[]>("/b1/settings/customers");

/** 전체 키워드 탭 [수정] (12-09): 고객사 키워드·원산지 표를 통째로 바꾼다. 원산지 빈칸 = 전 국가 */
export const saveCustomerKeywords = (id: string, keywords: CustomerSetting["keywords"]) =>
  apiFetch<CustomerSetting>(`/b1/settings/customers/${encodeURIComponent(id)}/keywords`, {
    method: "PUT",
    body: JSON.stringify({ keywords }),
  });

/** 원본 새 키워드 알림 (12-09): [확인]은 빈 목록, [제외하기]는 뺄 새 키워드 */
export const ackBaseKeywords = (id: string, exclude: CustomerSetting["keywords"]) =>
  apiFetch<CustomerSetting>(`/b1/settings/customers/${encodeURIComponent(id)}/keywords/ack`, {
    method: "POST",
    body: JSON.stringify({ keywords: exclude }),
  });

/** [원본으로 되돌리기] (12-09): 계약 고객사의 키워드 추가·제외를 모두 지운다 */
export const resetCustomerKeywords = (id: string) =>
  apiFetch<CustomerSetting>(`/b1/settings/customers/${encodeURIComponent(id)}/keywords`, { method: "DELETE" });

const MANUAL = "/b1/settings/customers/manual";

export const getManualCustomers = () => apiFetch<CustomerSetting[]>(MANUAL);

export const getManualStatus = () => apiFetch<CustomerStoreStatus>(`${MANUAL}/status`);

/** [다시 올리기]: 대기 중이면 드라이브에 올리고, 아니면 드라이브에서 다시 읽는다 */
export const syncManualCustomers = () => apiFetch<CustomerStoreStatus>(`${MANUAL}/sync`, { method: "POST" });

/** [드라이브에서 다시 받기] (12-12 KHS): 5분 기다리지 않고 바로 받고, 목록이 바뀌면 열린 주를 다시 판단 */
export const reloadCustomers = () =>
  apiFetch<CustomerReloadResult>("/b1/settings/customers/reload", { method: "POST" });

/** [키워드 추가] 팝업: 그 고객사 등록에 키워드를 더한다 (없으면 새로 만든다) */
export const addManualCustomer =(body: ManualCustomerInput) =>
  apiFetch<CustomerSetting>(MANUAL, { method: "POST", body: JSON.stringify(body) });

export const updateManualCustomer = (id: string, body: ManualCustomerInput) =>
  apiFetch<CustomerSetting>(`${MANUAL}/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(body) });

export const deleteManualCustomer = (id: string) =>
  apiFetch<void>(`${MANUAL}/${encodeURIComponent(id)}`, { method: "DELETE" });
