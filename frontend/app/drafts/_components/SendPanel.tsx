"use client";
// B2-05·08 승인 · 드라이브 보관 (KHW). 메일은 승인한 뒤 위 [복사]로 담당자가 메일 프로그램에서 직접 보낸다.
// Gmail 초안함 저장·발송 버튼은 12/3 KHW 결정으로 화면에서 뺐다(담당자가 Gmail 토큰 로그인을 못 해 오류만 남음).
// 백엔드 API(gmail-draft·send)는 남겨 두고, 다시 살릴지는 마지막에 기업과 상의한다.
// 초안을 바꿔 고르면 page.tsx가 key로 이 부품을 새로 만든다: 안내 문구·경고 확인 체크가 다른 초안으로 넘어가지 않게.
import { useState } from "react";
import { color } from "../../../components/ui/tokens";
import { approve, archiveDraft } from "../../../lib/api/b2/send";
import type { ArchiveRecord } from "../../../lib/types/b2";
import type { MailDraft } from "../../../lib/types/core";
import { isDropped } from "./DraftList";

const TEXT = {
  dropped:
    "이번 주 안내 대상에서 빠진 고객사 초안입니다. 승인할 수 없습니다. 고객사 판단 화면에서 다시 [유지]하고 초안을 다시 만들면 풀립니다.",
  ack: "경고를 확인했습니다",
  approve: "승인",
  approveOk: "승인했습니다.",
  howToSend: "승인했어요. 위 [복사]로 본문을 복사해 메일 프로그램에 붙여 넣고 보내 주세요.",
  sent: "발송함",
  archive: "드라이브에 보관",
  archiveAgain: "드라이브에 다시 보관",
  archiveOk: "드라이브에 보관했습니다.",
  archiveNeedApproval: "먼저 [승인]해 주세요. 승인한 뒤 드라이브에 보관할 수 있습니다.",
  archiveNoFolder: "드라이브 보관 폴더가 아직 정해지지 않았어요. 관리자에게 문의해 주세요.",
  archived: "드라이브 보관",
  archiveOpen: "드라이브에서 열기",
  archiveFailed: "드라이브 보관 실패",
  archiveSentKept: "메일은 이미 발송됐고 발송 기록은 그대로입니다. 원인을 고친 뒤 [드라이브에 다시 보관]을 눌러 주세요.",
};

export function SendPanel({
  draft, archive, folderSet, onChanged,
}: {
  draft: MailDraft;
  archive: ArchiveRecord | null;
  folderSet: boolean | null; // 보관 기록을 아직 못 읽었으면 null (모름 → 아무것도 안 띄움)
  onChanged: () => void;
}) {
  const [ack, setAck] = useState(false);
  const [msg, setMsg] = useState<{ text: string; error: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    setMsg(null);
    try {
      await fn();
      setMsg({ text: ok, error: false });
      onChanged();
    } catch (e) {
      setMsg({ text: e instanceof Error ? e.message : "실패", error: true });
    } finally {
      setBusy(false);
    }
  };
  const dropped = isDropped(draft);
  const sent = draft.status === "sent";
  // globals.css의 button.primary가 비활성 회색을 덮어써서, 막혔을 때는 primary를 빼서 회색으로 보이게 한다
  const approveBlocked = busy || dropped || draft.status !== "draft" || (draft.warnings.length > 0 && !ack);
  const canArchive = !dropped && (draft.status === "approved" || sent);
  const archiveBlocked = busy || !canArchive;
  return (
    <div style={{ marginTop: 8 }}>
      {dropped && (
        <p role="alert" style={{ color: color.danger, fontWeight: 700 }}>{TEXT.dropped}</p>
      )}
      {!dropped && draft.warnings.length > 0 && draft.status === "draft" && (
        <label style={{ display: "block", color: color.warning }}>
          <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> {TEXT.ack}
        </label>
      )}
      {/* 순서대로: 승인 → [복사]해서 메일 프로그램에서 보내기 → 드라이브 보관 */}
      <button type="button" className={approveBlocked ? undefined : "primary"} disabled={approveBlocked}
        onClick={() => run(() => approve(draft.id, ack), TEXT.approveOk)}>{TEXT.approve}</button>{" "}
      <button type="button" disabled={archiveBlocked} onClick={() => run(() => archiveDraft(draft.id), TEXT.archiveOk)}>
        {archive?.name ? TEXT.archiveAgain : TEXT.archive}
      </button>
      {folderSet === false && <span style={{ color: color.muted }}> {TEXT.archiveNoFolder}</span>}
      {!canArchive && !dropped && <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.archiveNeedApproval}</p>}
      {draft.status === "approved" && <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.howToSend}</p>}
      {draft.approved_by && <p style={{ color: color.muted }}>승인: {draft.approved_by} · {draft.approved_at}</p>}
      {sent && <p style={{ color: color.muted }}>{TEXT.sent}: {draft.sent_at}</p>}
      {archive?.name && (
        <p style={{ color: color.muted }}>
          {TEXT.archived}: {archive.name} · {archive.archived_by} · {archive.archived_at}
          {archive.link && (<>{" · "}<a href={archive.link} target="_blank" rel="noreferrer">{TEXT.archiveOpen}</a></>)}
        </p>
      )}
      {archive?.error && (
        <p role="alert" style={{ color: color.danger }}>
          {TEXT.archiveFailed}: {archive.error}{sent && <><br />{TEXT.archiveSentKept}</>}
        </p>
      )}
      {msg && (
        <p role={msg.error ? "alert" : undefined} style={{ color: msg.error ? color.danger : color.muted }}>{msg.text}</p>
      )}
    </div>
  );
}
