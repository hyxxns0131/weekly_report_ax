"use client";
// 주차 마감 (C-06, 12/7 KHW). 메일을 보낸 뒤 체크리스트를 채워 마감하면 바로 다음 주(월~일)가 열린다.
// 날짜가 지나도 저절로 넘어가지 않는다: 월요일에 지난주 메일을 마저 보내고, 마감한 그날부터 새 주를 수집한다.
// 체크리스트 = 그 주에 보낼 메일 하나씩(담당자용 + 안내 대상 고객사). 메일 프로그램에서 보낸 뒤 "보냄"을 체크한다.
// 승인은 보내기 전 단계라 따로 줄을 두지 않고, 승인 전 메일은 체크 칸을 잠근다(승인 없이 나간 메일이 없게, AGENTS.md 0-7).
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ErrorState } from "../../components/ui/ErrorState";
import { useRunStatus } from "../../components/ui/RunStatusContext";
import { color } from "../../components/ui/tokens";
import { markSent, unmarkSent } from "../../lib/api/b2/send";
import { closeRun, getCloseCheck, reopenRun } from "../../lib/api/core";
import type { CloseCheck, CloseMail, Run } from "../../lib/types/core";

const TEXT = {
  title: "보낼 메일 체크 · 이번 주 마감",
  desc: "메일 프로그램에서 보낸 메일을 하나씩 체크해 주세요. 모두 체크하고 마감하면 다음 주가 열려요.",
  due: (d: string) => `메일 보내는 날(${d})이 됐어요. 보낸 메일을 체크하고 마감해 주세요.`,
  staff: "담당자용 요약 메일",
  customer: (name: string) => `${name} 안내 메일`,
  sent: "보냄",
  approved: "승인됨 · 보내면 체크",
  notApproved: "승인 전",
  goApprove: "승인하러 가기",
  empty: "아직 만든 메일 초안이 없어요.",
  goDrafts: "보고서·메일로",
  close: "마감하고 다음 주 열기",
  closing: "마감하는 중…",
  closedTitle: "마감된 주차",
  closedBy: (by: string, at: string) => `${by} · ${at.slice(0, 16).replace("T", " ")} 마감`,
  reopen: "마감 풀기",
  reopenHelp: "마감을 풀어도 이미 열린 다음 주는 그대로 있어요.",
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

/** 오늘이 메일 보내는 날(보고 기간 다음 월요일) 이후인지 */
export function isMailDue(run: Run): boolean {
  const send = addDays(run.period_start, 7);
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate()) >= send;
}

function mailName(m: CloseMail, names: Record<string, string>): string {
  if (m.kind === "staff_summary") return TEXT.staff;
  const id = m.customer_id ?? "";
  return TEXT.customer(names[id] ?? id);
}

export function CloseWeekCard({ run, names }: { run: Run; names: Record<string, string> }) {
  const { reload, select } = useRunStatus();
  const [check, setCheck] = useState<CloseCheck | null>(null);
  const [busy, setBusy] = useState(false);
  const [closing, setClosing] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
      <section className="white-card" style={{ marginBottom: 20, padding: "18px 24px" }}>
        <h2 style={{ margin: "0 0 6px", fontSize: 18 }}>✔ {TEXT.closedTitle}</h2>
        <p style={{ margin: "0 0 12px", color: color.muted }}>{TEXT.closedBy(run.closed_by ?? "", run.closed_at)}</p>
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
    <section className="white-card" style={{ marginBottom: 20, padding: "18px 24px" }}>
      <h2 style={{ margin: "0 0 6px", fontSize: 18 }}>{TEXT.title}</h2>
      <p style={{ margin: "0 0 14px", color: due ? color.warning : color.muted }}>
        {due ? TEXT.due(md(addDays(run.period_start, 7))) : TEXT.desc}
      </p>
      {error && <ErrorState message={error} />}
      {check && check.mails.length === 0 && (
        <p style={{ margin: "0 0 14px" }}>
          {TEXT.empty} <Link href="/drafts/">{TEXT.goDrafts}</Link>
        </p>
      )}
      {check && check.mails.length > 0 && (
        <ul style={{ listStyle: "none", margin: "0 0 16px", padding: 0, display: "grid", gap: 8 }}>
          {check.mails.map((m) => {
            const locked = m.status === "draft";
            return (
              <li
                key={m.draft_id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  padding: "10px 14px",
                  borderRadius: 12,
                  background: color.frame,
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
                  <span style={{ fontWeight: 600, color: locked ? color.muted : color.text }}>{mailName(m, names)}</span>
                </label>
                {m.sent ? (
                  <span style={{ fontSize: 13, color: color.success }}>✔ {TEXT.sent}</span>
                ) : locked ? (
                  <span style={{ fontSize: 13, color: color.muted }}>
                    {TEXT.notApproved} · <Link href={`/drafts/?step=send&draft=${m.draft_id}`}>{TEXT.goApprove}</Link>
                  </span>
                ) : (
                  <span style={{ fontSize: 13, color: color.muted }}>{TEXT.approved}</span>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <button
        type="button"
        className="primary"
        onClick={() => {
          setClosing(true);
          void act(() => closeRun(run.id), () => select(null)).finally(() => setClosing(false));
        }}
        disabled={!check?.ready || busy}
      >
        {closing ? TEXT.closing : TEXT.close}
      </button>
      {check && !check.ready && check.mails.length > 0 && (
        <span style={{ marginLeft: 12, fontSize: 13, color: color.muted }}>{check.note}</span>
      )}
    </section>
  );
}
