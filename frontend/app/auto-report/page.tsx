"use client";
// 보고서 자동 생성 (KHS, 12/10). 버튼 하나로 자료 수집 → 선별·고객사 매칭 → 법령 → 보고서 → 메일 초안,
// 다른 버튼 하나로 Gmail 임시보관함까지. 발송은 하지 않는다 (AGENTS.md 0-7).
// 처리는 모두 백엔드(core/auto_report). 수집한 원문·선별 표는 이 화면에 보이지 않는다.

import { useCallback, useEffect, useRef, useState } from "react";
import { Badge } from "../../components/ui/Badge";
import { ErrorState } from "../../components/ui/ErrorState";
import { Loading } from "../../components/ui/Loading";
import { useRunStatus } from "../../components/ui/RunStatusContext";
import { color } from "../../components/ui/tokens";
import { ApiError } from "../../lib/api/client";
import { autoReportToGmail, getAutoReport, getMailFreshness, remakeAutoMail, runAutoReport } from "../../lib/api/core";
import type { AutoGmailOut, AutoStatus, Freshness } from "../../lib/types/core";
import { GmailResult } from "./_components/GmailResult";
import { MailResults, type SelectedMail } from "./_components/MailResults";
import { ReannouncePanel } from "./_components/ReannouncePanel";
import { SectionPanel } from "./_components/SectionPanel";
import { SourcePanel } from "./_components/SourcePanel";
import { StepPills } from "./_components/StepPills";

const TEXT = {
  title: "보고서 자동 생성",
  lead: "버튼 하나로 자료 수집부터 메일 초안까지 만들어요. 꼼꼼히 확인하려면 자료 선별·고객사 매칭 / 보고서·메일 탭을 쓰세요.",
  run: "⚡ 메일 한 번에 만들기",
  running: "만드는 중…",
  flow: "자료 수집 → AI가 관련/무관 판단 → 법령 → 재안내·오늘의 팁 → 보고서 조립 → 메일 초안 → AI 경고 정리 → 승인 (몇 분 걸려요)",
  hidden: "담당자가 이미 고친 값(관련/무관, 메일 본문, 저장한 재안내·팁)은 그대로 둬요. 고치려면 자료 선별·고객사 매칭 / 보고서·메일 탭에서.",
  cutoff: (d: string) => `마감일 ${d} 17시 전이에요. 지금 만들면 그 뒤에 올라오는 글은 빠져요.`,
  closed: "마감한 주차라 다시 만들 수 없어요.",
  reviewTitle: "검토 필요 항목이 남아 멈췄어요",
  reviewGo: "자료 선별·고객사 매칭 탭에서 관련/무관을 정한 뒤 다시 눌러 주세요.",
  reviewLink: "자료 선별·고객사 매칭으로 가기",
  failed: "만들다 멈췄어요",
  gmail: "✉ Gmail 임시보관함에 넣기",
  gmailBusy: "넣는 중…",
  confirm: (n: number) =>
    `메일 ${n}통을 승인하고 Gmail 임시보관함에 넣습니다.\n'확인 필요' 같은 경고가 있어도 넣어요(경고는 결과에 보여 줘요).\n발송은 하지 않습니다. 승인자는 로그인한 사용자로 남아요.\n계속할까요?`,
  gmailNote: "경고가 있어도 임시보관함에 넣고, 결과에 경고를 보여 줘요. 다른 고객사 이름이 든 메일만 넣지 않아요. 발송은 Gmail에서 직접 해요.",
  noMail: "메일 초안이 생기면 눌러요",
  remake: "↻ 메일 다시 만들기",
  remakeNote: "자료 수집은 다시 하지 않고, 지금 자료(담당자가 고친 값 포함)로 메일만 다시 만들어요. 고친 값은 AI가 덮어쓰지 않아요.",
};

const card = {
  background: color.card,
  borderRadius: 16,
  boxShadow: color.shadow,
  padding: 20,
  marginBottom: 16,
} as const;

export default function AutoReportPage() {
  const [st, setSt] = useState<AutoStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [gmail, setGmail] = useState<AutoGmailOut | null>(null);
  const [gmailBusy, setGmailBusy] = useState(false);
  const [mailCount, setMailCount] = useState(0);
  const [reload, setReload] = useState(0);
  const [fresh, setFresh] = useState<Freshness | null>(null);
  const [mailSel, setMailSel] = useState<SelectedMail | null>(null); // 섹션 칸 1~4를 고른 메일 기준으로
  const [freshTick, setFreshTick] = useState(0); // 재안내를 다시 고르면 freshness를 다시 읽는다
  const timer = useRef<number | null>(null);
  // 맨 위 '보고 주차'에서 고른 주차로 수집·메일을 만든다 (12/12 HS)
  const { state: runState } = useRunStatus();
  const pickedRun = runState.kind === "ok" ? runState.status.run.id : null;

  const load = useCallback(() => {
    if (pickedRun === null) return;
    getAutoReport(pickedRun)
      .then((s) => {
        setSt(s);
        setErr(null);
      })
      .catch((e: unknown) => setErr(e instanceof Error ? e.message : String(e)));
  }, [pickedRun]);

  useEffect(() => load(), [load]);

  const running = st?.job.state === "running";
  useEffect(() => {
    if (!running) return;
    timer.current = window.setInterval(load, 2000);
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, [running, load]);

  // 다 만들면 메일 목록을 다시 읽는다
  const doneAt = st?.job.state === "done" ? st.job.finished_at : null;
  useEffect(() => {
    if (doneAt) setReload((n) => n + 1);
  }, [doneAt]);

  const freshRun = st?.job.run_id ?? st?.run_id ?? null;
  useEffect(() => {
    if (freshRun === null) return;
    getMailFreshness(freshRun)
      .then(setFresh)
      .catch(() => setFresh(null));
  }, [freshRun, reload, freshTick, st?.job.state]);

  const remake = async () => {
    setStarting(true);
    setGmail(null);
    try {
      await remakeAutoMail(pickedRun);
      load();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setStarting(false);
    }
  };

  const start = async () => {
    setStarting(true);
    setGmail(null);
    try {
      await runAutoReport(pickedRun);
      load();
    } catch (e: unknown) {
      setErr(e instanceof ApiError || e instanceof Error ? e.message : String(e));
    } finally {
      setStarting(false);
    }
  };

  const toGmail = async () => {
    const runId = st?.job.run_id ?? st?.run_id;
    if (!runId) return;
    if (!window.confirm(TEXT.confirm(mailCount))) return;
    setGmailBusy(true);
    try {
      setGmail(await autoReportToGmail(runId));
      setReload((n) => n + 1);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setGmailBusy(false);
    }
  };

  if (!st && !err) return <Loading />;
  const job = st?.job;
  const runId = job?.run_id ?? st?.run_id ?? null;
  const locked = !st || st.closed || running || starting;
  // 다 만든 뒤에는 단계(왼쪽)와 출처별 수집 현황(오른쪽)을 나란히 (12/11 HS)
  const showSources = runId !== null && !!job && job.state !== "idle" && job.state !== "running";
  const gmailOff = gmailBusy || running || mailCount === 0 || !!st?.closed;

  return (
    <>
      <h1 style={{ fontSize: 22, marginBottom: 4 }}>{TEXT.title}</h1>
      <p style={{ color: color.muted, marginTop: 0 }}>{TEXT.lead}</p>
      {err && <ErrorState message={err} onRetry={load} />}

      <section style={card}>
        <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
          <button
            type="button"
            onClick={start}
            disabled={locked}
            style={{
              background: locked ? color.muted : color.primary,
              color: "#fff",
              border: "none",
              borderRadius: 10,
              padding: "12px 22px",
              fontSize: 16,
              fontWeight: 700,
              cursor: locked ? "not-allowed" : "pointer",
            }}
          >
            {running || starting ? TEXT.running : TEXT.run}
          </button>
          {runId !== null && (
            <button
              type="button"
              onClick={toGmail}
              disabled={gmailOff}
              title={mailCount === 0 ? TEXT.noMail : undefined}
              style={{
                background: "#0b3d91",
                color: "#fff",
                border: "none",
                borderRadius: 10,
                padding: "12px 22px",
                fontSize: 16,
                fontWeight: 700,
                cursor: gmailOff ? "not-allowed" : "pointer",
                opacity: gmailOff ? 0.6 : 1,
              }}
            >
              {gmailBusy ? TEXT.gmailBusy : TEXT.gmail}
            </button>
          )}
        </div>
        <div style={{ color: color.muted, fontSize: 13, marginTop: 8 }}>{TEXT.flow}</div>
        {runId !== null && <div style={{ color: color.muted, fontSize: 12, marginTop: 2 }}>{TEXT.gmailNote}</div>}
        {/* 자료 선별에 정할 것이 남았으면(blocked) 다시 만들어도 같은 곳에서 멈춘다 (12/12):
            버튼은 숨기고, 아래 '확인 필요' 상자가 있으면 그것 하나만 보여 준다 */}
        {fresh?.stale && fresh.blocked && !running && job?.state !== "needs_review" && (
          <div style={{ marginTop: 12, padding: 12, borderRadius: 10, background: "#fff4e5", fontSize: 14 }}>
            <b style={{ color: color.warning }}>⚠ {fresh.message}</b>
            <div style={{ marginTop: 4 }}>
              {TEXT.reviewGo} <a href="/collect/">{TEXT.reviewLink}</a>
            </div>
          </div>
        )}
        {fresh?.stale && !fresh.blocked && !running && (
          <div style={{ marginTop: 12, padding: 12, borderRadius: 10, background: "#fff4e5", fontSize: 14 }}>
            <b style={{ color: color.warning }}>⚠ {fresh.message}</b>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 8, flexWrap: "wrap" }}>
              <button
                type="button"
                onClick={remake}
                disabled={locked}
                style={{
                  background: locked ? color.muted : color.warning,
                  color: "#fff",
                  border: "none",
                  borderRadius: 8,
                  padding: "8px 16px",
                  fontWeight: 700,
                  cursor: locked ? "not-allowed" : "pointer",
                }}
              >
                {TEXT.remake}
              </button>
              <span style={{ fontSize: 12, color: color.muted }}>{TEXT.remakeNote}</span>
            </div>
          </div>
        )}
        {gmail && <GmailResult out={gmail} />}
        {st?.closed && <p style={{ color: color.danger, fontSize: 13 }}>{TEXT.closed}</p>}
        {st && !st.closed && st.before_cutoff && (
          <p style={{ color: color.warning, fontSize: 13 }}>{TEXT.cutoff(st.deadline)}</p>
        )}
        {job && job.steps.length > 0 && !showSources && <StepPills steps={job.steps} />}
        {job?.state === "needs_review" && (
          <div style={{ marginTop: 12, padding: 12, borderRadius: 10, background: "#fff4e5", fontSize: 14 }}>
            <b style={{ color: color.warning }}>{TEXT.reviewTitle}</b>
            <div style={{ marginTop: 4 }}>{job.message}</div>
            <div style={{ marginTop: 4 }}>
              {TEXT.reviewGo} <a href="/collect/">{TEXT.reviewLink}</a>
            </div>
          </div>
        )}
        {job?.state === "failed" && (
          <div style={{ marginTop: 12, color: color.danger, fontSize: 14 }}>
            <b>{TEXT.failed}</b>: {job.message}
          </div>
        )}
        {showSources && runId !== null && (
          <SourcePanel runId={runId} reload={reload} steps={job && job.steps.length > 0 ? <StepPills steps={job.steps} /> : null} />
        )}
        <p style={{ color: color.muted, fontSize: 12, marginBottom: 0 }}>{TEXT.hidden}</p>
      </section>

      {runId !== null && (
        <section style={card}>
          <SectionPanel runId={runId} reload={reload} mail={mailSel} />
          <MailResults
            runId={runId}
            reload={reload}
            job={job ?? null}
            onCount={setMailCount}
            onSelect={setMailSel}
          />
          <ReannouncePanel runId={runId} reload={reload} locked={locked} onChanged={() => setFreshTick((n) => n + 1)} />
        </section>
      )}
      {job?.reannounce_auto && (
        <p style={{ fontSize: 12, color: color.muted }}>
          <Badge tone="info">{job.reannounce_by_ai ? "AI가 고른 재안내" : "규칙으로 고른 재안내"}</Badge>{" "}
          {job.reannounce_reason}
        </p>
      )}
    </>
  );
}
