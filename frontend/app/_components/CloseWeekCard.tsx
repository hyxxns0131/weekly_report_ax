"use client";
// 주차 마감 (C-06, 12/7 KHW). 마감 = "그 주 메일을 다 예약했다"는 기록이다.
// 담당자는 마감일(그 주 마지막 평일, 12/10 SAMC)에 메일을 예약하고(월요일 8시 도착) 체크리스트를 채워 마감한다.
// 다음 주는 마감과 상관없이 날짜로 열린다(core/period.py). 마감 안 한 주도 목록에 "마감 전"으로 남는다.
// 체크리스트 = 그 주에 보낼 메일 하나씩(담당자용 + 안내 대상 고객사). 메일 프로그램에서 예약한 뒤 체크한다.
// 승인은 보내기 전 단계라 따로 줄을 두지 않고, 승인 전 메일은 체크 칸을 잠근다(승인 없이 나간 메일이 없게, AGENTS.md 0-7).
// 12/11 HS 시안: 홈 4칸 중 왼쪽 아래. 메일 줄마다 봉투 그림, 상태는 도장처럼.
// 12/10 SAMC 7번 답: 마감하면 곧바로 그 주 담당자용 요약 메일 1통을 드라이브 주 폴더에 저장한다(B2-08).
//   저장이 실패해도 마감은 그대로이고, 마감된 칸에 실패 이유와 [다시 저장]이 보인다.
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ErrorState } from "../../components/ui/ErrorState";
import { useRunStatus } from "../../components/ui/RunStatusContext";
import { color } from "../../components/ui/tokens";
import { archiveWeek, getArchive, markSent, unmarkSent } from "../../lib/api/b2/send";
import { closeRun, getCloseCheck, reopenRun } from "../../lib/api/core";
import type { ArchiveState } from "../../lib/types/b2";
import type { CloseCheck, CloseMail, Run } from "../../lib/types/core";

const TEXT = {
  title: "예약한 메일 체크 · 이번 주 마감",
  desc: "메일 프로그램에서 예약 발송한 메일을 하나씩 체크해 주세요. 마감일(그 주 마지막 평일, 보통 금요일)에 모두 체크하고 마감하면 돼요. 다음 주는 날짜가 되면 저절로 열려요.",
  due: (d: string) => `마감하는 날(${d})이에요. 메일을 예약하고 체크한 뒤 마감해 주세요.`,
  staff: "담당자용 요약 메일",
  customer: (name: string) => `${name} 안내 메일`,
  sent: "예약함",
  approved: "승인됨",
  approvedHelp: "승인됨 · 메일 프로그램에서 예약하면 체크해요",
  notApproved: "승인 전",
  goApprove: "승인하러 가기",
  empty: "아직 만든 메일 초안이 없어요.",
  goDrafts: "보고서·메일로",
  close: "이번 주 마감",
  closing: "마감하는 중…",
  closedTitle: "마감된 주차",
  closedBy: (by: string, at: string) => `${by} · ${at.slice(0, 16).replace("T", " ")} 마감`,
  reopen: "마감 풀기",
  reopenHelp: "마감은 기록이라 풀어도 다른 주차에는 영향이 없어요.",
  driveSaved: "드라이브에 저장했어요",
  driveOpen: "드라이브에서 열기",
  driveFailed: "드라이브 저장 실패",
  driveNone: "담당자용 요약 메일을 아직 드라이브에 저장하지 않았어요.",
  driveNoFolder: "드라이브 보관 폴더가 설정되지 않아 저장하지 않아요 (.env의 DRIVE_REPORTS_FOLDER_ID).",
  driveRetry: "다시 저장",
  driveSave: "드라이브에 저장",
  driveSaving: "저장하는 중…",
  driveHelp: "마감할 때 그 주 담당자용 요약 메일 1통만 주 폴더에 저장해요. 지난 메일은 보고서·메일 → ② 메일 확인·승인 아래 '지난 담당자용 요약'에서도 볼 수 있어요.",
  loadFailed: "체크리스트를 불러오지 못했습니다",
  failed: "바꾸지 못했습니다",
};

const DAYS = ["일", "월", "화", "수", "목", "금", "토"];

function addDays(iso: string, n: number): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d + n);
}

function md(d: Date): string {
  return `${d.getMonth() + 1}/${d.getDate()}(${DAYS[d.getDay()]})`;
}

/** 오늘이 마감하는 날(그 주 마지막 평일 = 서버가 준 shown_end) 이후인지 */
export function isMailDue(run: Run): boolean {
  const closeDay = addDays(run.shown_end, 0);
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate()) >= closeDay;
}

function mailName(m: CloseMail, names: Record<string, string>): string {
  if (m.kind === "staff_summary") return TEXT.staff;
  const id = m.customer_id ?? "";
  return TEXT.customer(names[id] ?? id);
}

export function CloseWeekCard({ run, names }: { run: Run; names: Record<string, string> }) {
  const { reload } = useRunStatus();
  const [check, setCheck] = useState<CloseCheck | null>(null);
  const [busy, setBusy] = useState(false);
  const [closing, setClosing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drive, setDrive] = useState<ArchiveState | null>(null);
  const [saving, setSaving] = useState(false);

  const loadDrive = useCallback(() => {
    getArchive(run.id).then(setDrive).catch(() => setDrive(null));
  }, [run.id]);

  useEffect(() => {
    if (run.closed_at) loadDrive();
  }, [loadDrive, run.closed_at]);

  // 저장 결과(성공·실패)는 서버 기록에 남으므로 여기서는 오류를 띄우지 않고 기록을 다시 읽는다
  async function saveDrive() {
    setSaving(true);
    try {
      await archiveWeek(run.id);
    } catch {
      // 실패 이유는 getArchive의 staff.error로 보인다
    } finally {
      setSaving(false);
      loadDrive();
    }
  }

  const load = useCallback(() => {
    getCloseCheck(run.id)
      .then(setCheck)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : TEXT.loadFailed));
  }, [run.id]);

  useEffect(() => {
    setCheck(null);
    setError(null);
    load();
  }, [load, run.closed_at]);

  async function act(fn: () => Promise<unknown>, after: () => Promise<void> | void) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await after();
    } catch (e) {
      setError(e instanceof Error ? e.message : TEXT.failed);
    } finally {
      setBusy(false);
    }
  }

  function toggle(m: CloseMail) {
    void act(
      () => (m.sent ? unmarkSent(m.draft_id) : markSent(m.draft_id)),
      async () => {
        load();
        await reload(); // 홈 숫자·배지도 함께
      },
    );
  }

  if (run.closed_at) {
    return (
      <section className="white-card home-cell close-card" style={{ padding: "16px 22px" }}>
        <h2 style={{ margin: "0 0 6px", fontSize: 18 }}>✔ {TEXT.closedTitle}</h2>
        <p style={{ margin: "0 0 12px", color: color.muted }}>{TEXT.closedBy(run.closed_by ?? "", run.closed_at)}</p>
        {drive && (
          <div style={{ margin: "0 0 14px", padding: "10px 14px", borderRadius: 12, background: color.frame, fontSize: 14 }}>
            {!drive.folder_set ? (
              <span style={{ color: color.muted }}>{TEXT.driveNoFolder}</span>
            ) : saving ? (
              <span style={{ color: color.muted }}>{TEXT.driveSaving}</span>
            ) : drive.staff?.error ? (
              <>
                <span style={{ color: color.danger }}>⚠ {TEXT.driveFailed}: {drive.staff.error}</span>{" "}
                <button type="button" onClick={() => void saveDrive()}>{TEXT.driveRetry}</button>
              </>
            ) : drive.staff?.name ? (
              <span>
                📁 {TEXT.driveSaved}: {drive.folder_name} / {drive.staff.name} · {drive.staff.archived_by} · {drive.staff.archived_at}
                {drive.staff.link && (
                  <>
                    {" · "}
                    <a href={drive.staff.link} target="_blank" rel="noreferrer">{TEXT.driveOpen}</a>
                  </>
                )}
              </span>
            ) : (
              <>
                <span style={{ color: color.muted }}>{TEXT.driveNone}</span>{" "}
                <button type="button" onClick={() => void saveDrive()}>{TEXT.driveSave}</button>
              </>
            )}
            <div style={{ marginTop: 6, fontSize: 12, color: color.muted }}>{TEXT.driveHelp}</div>
          </div>
        )}
        {error && <ErrorState message={error} />}
        <button type="button" onClick={() => void act(() => reopenRun(run.id), reload)} disabled={busy}>
          {TEXT.reopen}
        </button>
        <span style={{ marginLeft: 12, fontSize: 13, color: color.muted }}>{TEXT.reopenHelp}</span>
      </section>
    );
  }

  const due = isMailDue(run);
  return (
    <section className="white-card home-cell close-card" style={{ padding: "16px 22px" }}>
      <h2 style={{ margin: "0 0 4px", fontSize: 17 }}>{TEXT.title}</h2>
      <p style={{ margin: "0 0 10px", fontSize: 13, color: due ? color.warning : color.muted }}>
        {due ? TEXT.due(md(addDays(run.shown_end, 0))) : TEXT.desc}
      </p>
      {error && <ErrorState message={error} />}
      {check && check.mails.length === 0 && (
        <p style={{ margin: "0 0 14px" }}>
          {TEXT.empty} <Link href="/drafts/">{TEXT.goDrafts}</Link>
        </p>
      )}
      {check && check.mails.length > 0 && (
        <ul style={{ listStyle: "none", margin: "0 0 14px", padding: 0, display: "grid", gap: 6 }}>
          {check.mails.map((m) => {
            const locked = m.status === "draft";
            return (
              <li
                key={m.draft_id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  padding: "6px 14px",
                  borderRadius: 12,
                  background: "#f8fafd",
                  border: `1px solid ${color.border}`,
                }}
              >
                <label style={{ display: "flex", alignItems: "center", gap: 10, cursor: locked ? "default" : "pointer", flex: 1 }}>
                  <input
                    type="checkbox"
                    checked={m.sent}
                    disabled={locked || busy}
                    onChange={() => toggle(m)}
                    style={{ width: 18, height: 18 }}
                  />
                  <span className="mail-env" aria-hidden />
                  <span style={{ fontWeight: 600, color: locked ? color.muted : color.text }}>{mailName(m, names)}</span>
                </label>
                {m.sent ? (
                  <span className="mail-stamp sent">✔ {TEXT.sent}</span>
                ) : locked ? (
                  <span style={{ fontSize: 13, color: color.muted }}>
                    {TEXT.notApproved} · <Link href={`/drafts/?step=draft&draft=${m.draft_id}`}>{TEXT.goApprove}</Link>
                  </span>
                ) : (
                  <span className="mail-stamp ok" title={TEXT.approvedHelp}>{TEXT.approved}</span>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <div style={{ marginTop: "auto" }} />
      <div>
      <button
        type="button"
        className="primary"
        onClick={() => {
          setClosing(true);
          // 마감되면 곧바로 담당자용 요약을 드라이브에 저장한다 (실패해도 마감은 그대로, 12/10 SAMC)
          void act(
            () => closeRun(run.id),
            async () => {
              await archiveWeek(run.id).catch(() => undefined);
              await reload();
            },
          ).finally(() => setClosing(false));
        }}
        disabled={!check?.ready || busy}
      >
        {closing ? TEXT.closing : TEXT.close}
      </button>
      {check && !check.ready && check.mails.length > 0 && (
        <span style={{ marginLeft: 12, fontSize: 13, color: color.muted }}>{check.note}</span>
      )}
      </div>
    </section>
  );
}
