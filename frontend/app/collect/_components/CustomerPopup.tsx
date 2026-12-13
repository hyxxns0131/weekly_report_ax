"use client";
// 🏢 고객사 관리 팝업 (LSH, /collect · 12-03, 12-10 정리).
// 12-10: 오른쪽 고객사 칸과 겹치는 등록·키워드 표는 뺐다. 해외 제조사·삭제·드라이브 저장 상태만 (CustomerManage).
// 여는 곳: 주소 /collect/?customers=1 (사이드바 메뉴는 KHS 요청), 선별 탭 제목 옆 버튼.
// 같은 /collect 화면에서 사이드바를 눌러도 열리도록 주소의 customers 값을 지켜본다.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import type { CustomerSetting } from "../../../lib/types/b1";
import { CustomerManage } from "./CustomerManage";
import { HelpTip } from "./HelpTip";
import { Modal } from "./Modal";

export const CUSTOMER_PARAM = "customers";

const TEXT = {
  title: "🏢 고객사 관리 · 제조사·삭제",
  help: "해외 제조사를 고치거나 고객사를 지우면 이번 주 판단에 바로 반영됩니다. 고객사 추가·키워드는 오른쪽 고객사 칸에서 합니다.",
};

function Popup({ customers, onClose, onChanged }: { customers: CustomerSetting[]; onClose: () => void; onChanged: () => void }) {
  return (
    <Modal title={TEXT.title} help={<HelpTip lines={[TEXT.help]} />} onClose={onClose}>
      <CustomerManage customers={customers} onChanged={onChanged} />
    </Modal>
  );
}

/** 주소에 ?customers=1 이 있으면 팝업을 연다. 닫으면 주소에서 뺀다. Suspense 안에서 쓴다. */
export function CustomerPopupGate({ customers, onChanged }: { customers: CustomerSetting[]; onChanged: () => void }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  if (!params.get(CUSTOMER_PARAM)) return null;
  const close = () => {
    const next = new URLSearchParams(params.toString());
    next.delete(CUSTOMER_PARAM);
    const q = next.toString();
    router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
  };
  return <Popup customers={customers} onClose={close} onChanged={onChanged} />;
}
