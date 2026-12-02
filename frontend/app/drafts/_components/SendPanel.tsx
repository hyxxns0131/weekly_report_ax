"use client";
// B2-05·08 Gmail 초안함 · 승인 · 발송 · 드라이브 보관 (KHW). 발송은 승인된 초안만, [발송]은 확인 창을 한 번 더 띄운다.
// 보관은 발송 뒤 자동으로 하고, 승인한 메일(발송 꺼짐일 때 직접 보낸 경우)이나 보관 실패 뒤에는 [드라이브에 보관]으로 한다.
// 초안을 바꿔 고르면 page.tsx가 key로 이 부품을 새로 만든다: 안내 문구·경고 확인 체크가 다른 초안으로 넘어가지 않게.
import { useState } from "react";
import { color } from "../../../components/ui/tokens";
import { approve, archiveDraft, send, toGmailDraft } from "../../../lib/api/b2/send";
import type { ArchiveRecord, SendInfo } from "../../../lib/types/b2";
import type { MailDraft } from "../../../lib/types/core";
import { isDropped } from "./DraftList";

const TEXT = {
  dropped:
    "이번 주 안내 대상에서 빠진 고객사 초안입니다. 승인·발송할 수 없습니다. 고객사 판단 화면에서 다시 [유지]하고 초안을 다시 만들면 풀립니다.",
  ack: "경고를 확인했습니다",
  gmail: "Gmail 초안함에 저장",
  gmailAgain: "Gmail 초안함에 다시 저장",
  gmailOk: "Gmail 초안함에 저장했습니다. Gmail [임시보관함]에서 볼 수 있습니다.",
  gmailSaved: "Gmail 초안함에 저장됨 (본문을 고쳤다면 다시 저장해 주세요. 발송할 때는 승인한 본문으로 자동으로 맞춥니다)",
  approve: "승인",
  approveOk: "승인했습니다.",
  send: "발송",
  sendOk: "발송했습니다. 드라이브 보관 결과는 아래에 나옵니다.",
  confirmSend: "이 메일을 지금 보낼까요? 보낸 메일은 되돌릴 수 없습니다.",
  // 관리자 설정 이름(.env 등)은 담당자 화면에 쓰지 않는다. 관리자는 연결 설정 화면에서 본다.
  sendOff: "발송 기능이 꺼져 있어요(관리자 설정). 승인 후 Gmail 초안함에 저장하면 Gmail에서 보낼 수 있어요.",
  sent: "발송함",
  noStaffTo: "받는 사람이 아직 정해지지 않았어요. 관리자에게 문의해 주세요.",
  noCustomerTo: "고객사 메일 주소는 연결 전입니다(미팅 뒤). 승인 → Gmail 초안함에 저장한 뒤 Gmail에서 받는 사람을 넣어 주세요.",
  staffTo: (n: number) => `받는 사람: 담당자 ${n}명`,
  // mail.json body_format: html이면 일반 글과 표가 있는 HTML을 함께 넣는다
  bodyFormat: (f: string) => (f === "html" ? "본문: HTML 표 + 일반 글" : "본문: 일반 글만"),
  archive: "드라이브에 보관",
  archiveAgain: "드라이브에 다시 보관",
  archiveOk: "드라이브에 보관했습니다.",
  archiveNeedApproval: "먼저 [승인]해 주세요. 승인한 뒤 Gmail 초안함 저장·발송·보관을 할 수 있습니다.",
  archiveNoFolder: "드라이브 보관 폴더가 아직 정해지지 않았어요. 관리자에게 문의해 주세요.",
  archived: "드라이브 보관",
  archiveOpen: "드라이브에서 열기",
  archiveFailed: "드라이브 보관 실패",
  archiveSentKept: "메일은 이미 발송됐고 발송 기록은 그대로입니다. 원인을 고친 뒤 [드라이브에 다시 보관]을 눌러 주세요.",
};

export function SendPanel({
  draft, info, archive, folderSet, onChanged,
}: {
  draft: MailDraft;
  info: SendInfo;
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
  const staff = draft.kind === "staff_summary";
  const hasTo = staff && info.staff_to_count > 0;
  // globals.css의 button.primary가 비활성 회색을 덮어써서, 막혔을 때는 primary를 빼서 회색으로 보이게 한다
  const approveBlocked = busy || dropped || draft.status !== "draft" || (draft.warnings.length > 0 && !ack);
  const gmailBlocked = busy || dropped || draft.status !== "approved";
  const sendBlocked = busy || draft.status !== "approved" || !info.mail_send_enabled || !hasTo;
  const canArchive = !dropped && (draft.status === "approved" || sent);
  const archiveBlocked = busy || !canArchive;
  const onSend = () => {
    if (!window.confirm(TEXT.confirmSend)) return;
    void run(() => send(draft.id), TEXT.sendOk);
  };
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
      <p style={{ color: color.muted, margin: "4px 0" }}>
        {staff ? (hasTo ? TEXT.staffTo(info.staff_to_count) : TEXT.noStaffTo) : TEXT.noCustomerTo}
        {" · "}{TEXT.bodyFormat(info.body_format)}
      </p>
      {/* 순서대로: 승인 → Gmail 초안함 저장 → 발송 → 보관. Gmail 초안은 Gmail에서 바로 보낼 수 있어 승인 뒤에만 저장한다 */}
      <button type="button" className={approveBlocked ? undefined : "primary"} disabled={approveBlocked}
        onClick={() => run(() => approve(draft.id, ack), TEXT.approveOk)}>{TEXT.approve}</button>{" "}
      <button type="button" disabled={gmailBlocked}
        onClick={() => run(() => toGmailDraft(draft.id), TEXT.gmailOk)}>
        {draft.gmail_draft_id ? TEXT.gmailAgain : TEXT.gmail}
      </button>{" "}
      <button type="button" className={sendBlocked ? undefined : "primary"} disabled={sendBlocked} onClick={onSend}>
        {TEXT.send}
      </button>
      {" "}
      <button type="button" disabled={archiveBlocked} onClick={() => run(() => archiveDraft(draft.id), TEXT.archiveOk)}>
        {archive?.name ? TEXT.archiveAgain : TEXT.archive}
      </button>
      {!info.mail_send_enabled && <span style={{ color: color.muted }}> {TEXT.sendOff}</span>}
      {folderSet === false && <span style={{ color: color.muted }}> · {TEXT.archiveNoFolder}</span>}
      {!canArchive && !dropped && <p style={{ color: color.muted, margin: "4px 0" }}>{TEXT.archiveNeedApproval}</p>}
      {draft.gmail_draft_id && !sent && <p style={{ color: color.muted }}>{TEXT.gmailSaved}</p>}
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
