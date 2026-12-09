"use client";
// B2-05 승인·발송 기록 (KHW). 메일은 승인한 뒤 [복사]로 담당자가 메일 프로그램에서 직접 보낸다.
// Gmail 초안함 저장·발송 버튼은 12/3 KHW 결정으로 화면에서 뺐다(담당자가 Gmail 토큰 로그인을 못 해 오류만 남음).
// 백엔드 API(gmail-draft·send)는 남겨 두고, 다시 살릴지는 마지막에 기업과 상의한다.
// 12/8 KHW: [승인] 버튼은 '② 메일 확인·승인'의 위쪽 버튼 줄(DraftEditor)로 옮겼다.
//   여기는 그 결과 기록(대상 제외 안내, 승인자·시각, 발송)만 보여 준다.
// 12/10 SAMC: 드라이브 저장은 주차 마감 때 담당자용 요약만 (이번 주 현황 마감 칸, 아래 '지난 담당자용 요약').
import { color } from "../../../components/ui/tokens";
import type { MailDraft } from "../../../lib/types/core";
import { isDropped } from "./DraftList";

const TEXT = {
  dropped:
    "이번 주 안내 대상에서 빠진 고객사 초안입니다. 승인할 수 없습니다. 고객사 판단 화면에서 다시 [유지]하고 초안을 다시 만들면 풀립니다.",
  approved: "승인",
  sent: "발송함",
};

export function SendPanel({ draft }: { draft: MailDraft }) {
  const sent = draft.status === "sent";
  return (
    <div style={{ marginTop: 4, fontSize: 13 }}>
      {isDropped(draft) && (
        <p role="alert" style={{ color: color.danger, fontWeight: 700 }}>{TEXT.dropped}</p>
      )}
      {draft.approved_by && (
        <p style={{ color: color.muted, margin: "2px 0" }}>{TEXT.approved}: {draft.approved_by} · {draft.approved_at}</p>
      )}
      {sent && <p style={{ color: color.muted, margin: "2px 0" }}>{TEXT.sent}: {draft.sent_at}</p>}
    </div>
  );
}
