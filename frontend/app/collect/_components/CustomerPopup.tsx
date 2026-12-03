"use client";
// 🔑 고객사 키워드 등록 팝업 (LSH, /collect · 12-03).
// 보고서용 고객사 등록 + 전체 고객사 키워드를 한 팝업에 함께 보인다(기능·화면은 설정 탭에 있던 그대로).
// 여는 곳: 주소 /collect/?customers=1 (사이드바 메뉴는 KHS 요청), 선별 탭 제목 옆 버튼.
// 같은 /collect 화면에서 사이드바를 눌러도 열리도록 주소의 customers 값을 지켜본다.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { CustomerKeywords } from "./CustomerKeywords";
import { HelpTip } from "./HelpTip";
import { Modal } from "./Modal";

export const CUSTOMER_PARAM = "customers";

const TEXT = {
  title: "🔑 고객사 키워드 등록",
  help: "고객사를 등록하거나 키워드를 더하면 이번 주 판단에 바로 반영됩니다.",
};

function Popup({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
  return (
    <Modal title={TEXT.title} help={<HelpTip lines={[TEXT.help]} />} onClose={onClose}>
      <CustomerKeywords folded={false} onChanged={onChanged} />
    </Modal>
  );
}

/** 주소에 ?customers=1 이 있으면 팝업을 연다. 닫으면 주소에서 뺀다. Suspense 안에서 쓴다. */
export function CustomerPopupGate({ onChanged }: { onChanged: () => void }) {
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
  return <Popup onClose={close} onChanged={onChanged} />;
}
