"use client";
// 주차 마감 (C-06, 12/7 KHW). 메일을 보낸 뒤 체크리스트를 채워 마감하면 바로 다음 주(월~일)가 열린다.
// 날짜가 지나도 저절로 넘어가지 않는다: 월요일에 지난주 메일을 마저 보내고, 마감한 그날부터 새 주를 수집한다.
// 체크 항목은 서버(core/runs/close.py)가 정한다. "메일 프로그램에서 보냈어요"만 담당자가 직접 체크한다.
import { useEffect, useState } from "react";
import { ErrorState } from "../../components/ui/ErrorState";
import { useRunStatus } from "../../components/ui/RunStatusContext";
import { color } from "../../components/ui/tokens";
import { closeRun, getCloseCheck, reopenRun } from "../../lib/api/core";
import type { CloseCheck, Run } from "../../lib/types/core";

const TEXT = {
  title: "이번 주 마감",
  desc: "메일을 보낸 뒤 마감하면 다음 주가 열려요. 마감한 그날부터 새 주 자료를 모을 수 있어요.",
  due: (d: string) => `메일 보내는 날(${d})이 됐어요. 메일을 보냈으면 마감해 주세요.`,
  close: "마감하고 다음 주 열기",
  closing: "마감하는 중…",
  closedTitle: "마감된 주차",
  closedBy: (by: string, at: string) => `${by} · ${at.slice(0, 16).replace("T", " ")} 마감`,
  reopen: "마감 풀기",
  reopenHelp: "마감을 풀어도 이미 열린 다음 주는 그대로 있어요.",
  loadFailed: "마감 체크리스트를 불러오지 못했습니다",
  failed: "마감하지 못했습니다",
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

export function CloseWeekCard({ run }: { run: Run }) {
  const { reload, select } = useRunStatus();
  const [check, setCheck] = useState<CloseCheck | null>(null);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setCheck(null);
    setSent(false);
    setError(null);
    getCloseCheck(run.id)
      .then(setCheck)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : TEXT.loadFailed));
  }, [run.id, run.closed_at]);

  async function onClose() {
    setBusy(true);
    setError(null);
    try {
      await closeRun(run.id, sent);
      select(null); // 새로 열린 다음 주(최신 주차)로
    } catch (e) {
      setError(e instanceof Error ? e.message : TEXT.failed);
    } finally {
      setBusy(false);
    }
  }

  async function onReopen() {
    setBusy(true);
    setError(null);
    try {
      await reopenRun(run.id);
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : TEXT.failed);
    } finally {
      setBusy(false);
    }
  }

  if (run.closed_at) {
    return (
      <section className="white-card" style={{ marginBottom: 20, padding: "18px 24px" }}>
        <h2 style={{ margin: "0 0 6px", fontSize: 18 }}>✔ {TEXT.closedTitle}</h2>
        <p style={{ margin: "0 0 12px", color: color.muted }}>{TEXT.closedBy(run.closed_by ?? "", run.closed_at)}</p>
        {error && <ErrorState message={error} />}
        <button type="button" onClick={onReopen} disabled={busy}>
          {TEXT.reopen}
        </button>
        <span style={{ marginLeft: 12, fontSize: 13, color: color.muted }}>{TEXT.reopenHelp}</span>
      </section>
    );
  }

  const due = isMailDue(run);
  const canClose = !!check && check.ready && sent && !busy;
  return (
    <section className="white-card" style={{ marginBottom: 20, padding: "18px 24px" }}>
      <h2 style={{ margin: "0 0 6px", fontSize: 18 }}>{TEXT.title}</h2>
      <p style={{ margin: "0 0 12px", color: due ? color.warning : color.muted }}>
        {due ? TEXT.due(md(addDays(run.period_start, 7))) : TEXT.desc}
      </p>
      {error && <ErrorState message={error} />}
      {check && (
        <ul style={{ listStyle: "none", margin: "0 0 14px", padding: 0, display: "grid", gap: 8 }}>
          {check.items.map((item) => (
            <li key={item.key}>
              {item.auto ? (
                <span style={{ color: item.ok ? color.success : color.text }}>
                  {item.ok ? "✔" : "○"} {item.label}
                </span>
              ) : (
                <label style={{ cursor: "pointer" }}>
                  <input type="checkbox" checked={sent} onChange={(e) => setSent(e.target.checked)} /> {item.label}
                </label>
              )}
              {item.note && <span style={{ marginLeft: 8, fontSize: 13, color: color.muted }}>{item.note}</span>}
            </li>
          ))}
        </ul>
      )}
      <button type="button" className="primary" onClick={onClose} disabled={!canClose}>
        {busy ? TEXT.closing : TEXT.close}
      </button>
    </section>
  );
}
