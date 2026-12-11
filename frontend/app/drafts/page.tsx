"use client";
// 보고서·메일 (B2-01~05·07·08, KHW). DESIGN.md 8장. 자동 발송 없음: 초안 → 승인 → 발송.
// 단계 바(KHS)의 ?step=report|draft에 따라 그 단계 것만 보여 준다. ?step=이 없으면 서버 상태로 정한다(12/11, StepBody).
// ?step=draft&draft={id}로 오면 ②에서 그 메일을 골라 둔다(현황 할 일·보고서 자동 생성 탭 [메일 내용 고치기]).
// 12/11 HS: 보고서 자동 생성 탭과 같은 회차·같은 저장 칸을 쓴다. 메일을 만든 뒤 자료가 바뀌면(freshness)
// 서버 문구와 [메일 다시 만들기](= 보고서 재조립 → 메일 초안 만들기)를 보여 준다. 저절로 다시 만들지 않는다.
//   ① report: 보고서 조립·오늘의 팁·미리보기  ② draft: 메일 확인·승인 (초안 만들기·고치기·메일 모양·승인·복사·보관·이력)
// 12/8 KHW: 예전 ③ send(승인·복사)는 화면이 ②와 거의 같아 ②로 합쳤다. 예전 주소 ?step=send는 ②로 연다.

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { RunGate } from "../../components/ui/RunGate";
import { color } from "../../components/ui/tokens";
import { getDrafts, makeDrafts } from "../../lib/api/b2/drafts";
import { getCustomers } from "../../lib/api/b1/settings";
import { ApiError } from "../../lib/api/client";
import { getMailFreshness, getRunStatus } from "../../lib/api/core";
import { buildReport, getReportReady, getSectionCounts, getSectionOrder } from "../../lib/api/b2/report";
import type { ReportOut, SectionId } from "../../lib/types/b2";
import type { Freshness, MailDraft, Run } from "../../lib/types/core";
import { DraftEditor } from "./_components/DraftEditor";
import { DraftList, draftName } from "./_components/DraftList";
import { HistoryPanel } from "./_components/HistoryPanel";
import { StaffMailHistory } from "./_components/StaffMailHistory";
import { ReannouncePanel } from "./_components/ReannouncePanel";
import { ReportPreview } from "./_components/ReportPreview";
import { SectionOrderPanel } from "./_components/SectionOrderPanel";
import { SendPanel } from "./_components/SendPanel";
import { TipPanel } from "./_components/TipPanel";

const TEXT = {
  title: "보고서·메일",
  report: "보고서 조립",
  rebuild: "보고서 재조립",
  buildHint: "섹션 순서·법령 재안내·오늘의 팁을 다 정한 뒤 눌러 주세요. 저장만 해서는 미리보기·메일에 들어가지 않아요.",
  stale: "⚠ 바뀐 내용이 있어요 · [보고서 재조립]을 눌러야 미리보기·메일에 들어가요",
  stalePreview: "아래 미리보기는 바뀌기 전 내용이에요.",
  drafts: "메일 초안 만들기",
  empty: "아직 초안이 없습니다. [메일 초안 만들기]를 눌러 주세요. 보고서를 다시 조립한 뒤 초안을 만듭니다.",
  reportHint: "위에서 다 정한 뒤 [보고서 조립]을 누르면 이번 주 보고서 미리보기가 나옵니다.",
  draftHint: "[메일 초안 만들기]를 누르면 ① 보고서를 다시 조립해 그 내용으로 초안을 만듭니다. 내용이 바뀐 메일은 본문도 새 초안으로 바뀌어요(전에 고친 본문은 [수정 이력]에 남아요). 메일마다 고치고 [저장] → [승인] → [복사]해서 메일 프로그램에서 보내 주세요.",
  nextDraft: "다음: ② 메일 확인·승인 →",
  currentMail: "📧 지금 보는 메일:",
  unsaved: "본문에 저장하지 않은 수정이 있습니다. 넘어가면 그 수정은 사라집니다. 계속할까요?",
  unsavedRegen: "⚠ 저장하지 않은 수정이 있어요!\n\n초안을 다시 만들면 이 수정은 사라져요(저장하지 않아 수정 이력에도 없어요).\n[취소]를 누르고 먼저 [저장]해 주세요. 그래도 다시 만들까요?",
  // b1 결과가 409일 때 (자료 선별에 '검토 필요'가 남음, b1 #86). 문구 본문은 b1이 준 그대로 띄운다.
  blockedTitle: "아직 보고서를 만들 수 없어요",
  blockedLink: "① 자료 선별 화면으로 가기 →",
  blockedRecheck: "다시 확인",
  blockedHint: "자료 선별에서 모두 정한 뒤 [다시 확인]을 누르면 버튼이 다시 열려요.",
  // ?step= 없이 열었을 때 서버 상태로 시작 단계를 정하는 동안 (12/11 HS)
  pickingStep: "이번 주 진행 상황을 확인하는 중…",
  // 메일을 만든 뒤 자료가 바뀌었을 때 (12/11 HS, GET /core/auto-report/{run}/freshness). 문구 본문은 서버 message
  remake: "↻ 메일 다시 만들기",
  remakeNote: "[보고서 재조립] 뒤 [메일 초안 만들기]를 차례로 해요. 저절로 다시 만들지 않아요. 내용이 바뀐 메일은 본문이 새 초안으로 바뀌고, 전에 고친 본문은 [수정 이력]에 남아요.",
};

/** 자료 선별에 '검토 필요'가 남아 [보고서 조립]·[메일 초안 만들기]를 잠갔을 때 띄우는 안내 */
function BlockedNotice({ message, busy, onRecheck }: { message: string; busy: boolean; onRecheck: () => void }) {
  return (
    <div style={{ margin: "0 0 12px", padding: "12px 14px", borderRadius: 10, border: `1px solid ${color.warning}`, background: "#fff7ed" }}>
      <p style={{ margin: "0 0 4px", fontWeight: 700, color: color.warning }}>⚠ {TEXT.blockedTitle}</p>
      <p style={{ margin: "0 0 8px" }}>{message}</p>
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <Link href="/collect/" style={{ fontWeight: 600 }}>{TEXT.blockedLink}</Link>
        <button type="button" disabled={busy} onClick={onRecheck}>{TEXT.blockedRecheck}</button>
        <span style={{ color: color.muted, fontSize: 13 }}>{TEXT.blockedHint}</span>
      </div>
    </div>
  );
}

// 발송 설정을 못 읽으면 발송을 막아 둔다

type Step = "report" | "draft";
const STEP_KEYS: Step[] = ["report", "draft"];

/** 오른쪽에 지금 어느 메일을 보고 있는지 (왼쪽 목록의 하늘색 칸과 같은 이름) */
function CurrentMail({ name }: { name: string }) {
  return (
    <p style={{ margin: "0 0 8px", padding: "6px 10px", borderRadius: 8, background: color.primarySoft, color: color.primary, fontWeight: 700 }}>
      {TEXT.currentMail} {name}
    </p>
  );
}

function NextLink({ href, label }: { href: string; label: string }) {
  return (
    <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 16 }}>
      <Link href={href} className="primary" style={{ padding: "8px 16px", borderRadius: 8, background: color.primary, color: "#fff", textDecoration: "none", fontWeight: 600 }}>
        {label}
      </Link>
    </div>
  );
}

function Body({ run, step, initialDraft }: { run: Run; step: Step; initialDraft: number | null }) {
  const [report, setReport] = useState<ReportOut | null>(null);
  // 고객사 표시 이름 (가명 ID → 이름). 보고서를 조립하지 않은 채 탭을 옮기거나 새로 열어도
  // 목록이 내부 ID(HB… 등)로 보이지 않게, 화면을 열 때 따로 받아 둔다. (b2 백엔드가 쓰는 것과 같은 b1 설정 API)
  const [savedNames, setSavedNames] = useState<Record<string, string>>({});
  useEffect(() => {
    getCustomers()
      .then((rows) => setSavedNames(Object.fromEntries(rows.map((r) => [r.customer_id, r.display_name]))))
      .catch(() => setSavedNames({}));
  }, []);
  const [drafts, setDrafts] = useState<MailDraft[]>([]);
  // 현황 화면 할 일의 메일 이름표로 오면(?draft=id) 그 메일을 골라 둔다 (12/6)
  const [selected, setSelected] = useState<number | null>(initialDraft);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // B2-04: 본문에 저장하지 않은 수정이 있는지 (DraftEditor가 알려 준다).
  const [dirty, setDirty] = useState(false);
  // 자료 선별에 '검토 필요'가 남아 있으면 b1 문구 (있으면 보고서 조립·초안 만들기를 잠근다)
  const [blocked, setBlocked] = useState<string | null>(null);
  // 이 주에 조립한 보고서가 있는지 (버튼 이름 [보고서 조립] / [보고서 재조립]), 조립 뒤 바뀐 내용이 있는지 (12/9 KHW)
  const [built, setBuilt] = useState(false);
  const [stale, setStale] = useState(false);

  const checkReady = useCallback(async () => {
    try {
      const r = await getReportReady(run.id);
      setBlocked(r.blocked ? r.message ?? "" : null);
      setBuilt(r.built);
    } catch {
      setBlocked(null); // 확인을 못 하면 잠그지 않는다 (조립할 때 오류 칸에 보여 준다)
    }
  }, [run.id]);

  useEffect(() => {
    void checkReady();
  }, [checkReady]);

  // 섹션별 건수를 받아 순서 상자에 "빠짐"을 보여 준다 (12/4 KHW). 보고서는 저장하지 않는다.
  // 화면을 열 때와 세 칸(순서·재안내·팁)을 저장할 때마다 다시 읽는다. 못 받으면 null(모름)로 둔다.
  const [preCounts, setPreCounts] = useState<Partial<Record<SectionId, number>> | null>(null);
  const [countsTick, setCountsTick] = useState(0);
  useEffect(() => {
    if (step !== "report" || blocked !== null) return;
    getSectionCounts(run.id).then((r) => setPreCounts(r.counts)).catch(() => setPreCounts(null));
  }, [run.id, step, blocked, countsTick]);
  // 이번 주 뺀 섹션: 재안내·팁 칸에 "뺀 섹션이라 안 들어가요"를 보여 주려고 같이 읽는다 (12/9)
  const [dropped, setDropped] = useState<SectionId[]>([]);
  useEffect(() => {
    if (step !== "report") return;
    getSectionOrder(run.id).then((r) => setDropped(r.dropped ?? [])).catch(() => setDropped([]));
  }, [run.id, step, countsTick]);

  // 메일을 만든 뒤 자료가 바뀌었는지 (12/11 HS): 화면을 열 때·저장할 때·조립·메일 만들기 뒤마다 다시 읽는다.
  // 보고서 자동 생성 탭과 같은 판단(서버 지문 비교). 못 읽으면 null(안내를 띄우지 않음, 조립·만들기는 막지 않는다).
  const [fresh, setFresh] = useState<Freshness | null>(null);
  const [freshTick, setFreshTick] = useState(0);
  const recheckFresh = () => setFreshTick((n) => n + 1);
  useEffect(() => {
    let alive = true;
    getMailFreshness(run.id)
      .then((f) => { if (alive) setFresh(f); })
      .catch(() => { if (alive) setFresh(null); });
    return () => {
      alive = false;
    };
  }, [run.id, freshTick]);
  const mailStale = fresh?.stale === true;

  // 세 칸 중 하나를 저장했다: 보고서는 다시 조립하지 않고 '바뀐 내용 있음'만 표시한다 (12/9 KHW: 몰래 반영되면 헷갈림)
  function changed() {
    setStale(true);
    setCountsTick((n) => n + 1);
    recheckFresh();
  }

  // 409(검토 필요 남음)면 오류 칸 대신 잠금 안내로 보여 준다. 아니면 오류 문구를 돌려준다.
  function failMessage(e: unknown): string | null {
    if (e instanceof ApiError && e.status === 409) {
      setBlocked(e.message);
      return null;
    }
    return e instanceof Error ? e.message : "실패";
  }

  const load = useCallback(async () => {
    setFreshTick((n) => n + 1); // 본문 저장·승인·되돌리기 뒤에도 다시 읽는다
    try {
      const d = await getDrafts(run.id);
      setDrafts(d);
      setSelected((s) => (s !== null && d.some((x) => x.id === s) ? s : d[0]?.id ?? null));
    } catch (e) {
      setError(e instanceof Error ? e.message : "불러오지 못했습니다");
    }
  }, [run.id]);

  useEffect(() => {
    void load();
  }, [load]);

  // 저장 안 한 수정이 있을 때 창을 닫거나(새로 고침 포함) 다른 메뉴로 가려 하면 먼저 묻는다.
  useEffect(() => {
    if (!dirty) return;
    const onUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    const onLinkClick = (e: MouseEvent) => {
      const link = e.target instanceof Element ? e.target.closest("a[href]") : null;
      if (link && !window.confirm(TEXT.unsaved)) {
        e.preventDefault();
        e.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", onUnload);
    document.addEventListener("click", onLinkClick, true);
    return () => {
      window.removeEventListener("beforeunload", onUnload);
      document.removeEventListener("click", onLinkClick, true);
    };
  }, [dirty]);

  function confirmLeave(): boolean {
    return !dirty || window.confirm(TEXT.unsaved);
  }

  function selectDraft(id: number) {
    if (id === selected || !confirmLeave()) return;
    setSelected(id);
  }

  async function act(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(failMessage(e));
    } finally {
      setBusy(false);
    }
  }

  // [보고서 조립] / [보고서 재조립]: 화면 아래(세 칸 다음)에서 누른다
  const assemble = () => act(async () => {
    const r = await buildReport(run.id);
    setReport(r);
    setPreCounts(r.section_counts);
    setBlocked(null);
    setBuilt(true);
    setStale(false);
    recheckFresh();
  });

  // [메일 초안 만들기] 전: 저장 안 한 수정이 있으면 강하게 경고 (다시 만들면 본문이 새 초안으로 바뀔 수 있음)
  function confirmRegen(): boolean {
    return !dirty || window.confirm(TEXT.unsavedRegen);
  }

  // [메일 초안 만들기]·[메일 다시 만들기] (12/11 HS): 보고서를 다시 조립한 뒤 그 내용으로 메일을 만든다.
  // 버튼을 눌러야만 한다(저절로 다시 만들지 않음). 다 만든 뒤 freshness를 다시 읽어 안내를 지운다.
  const remakeMail = () => {
    if (!confirmRegen()) return;
    void act(async () => {
      setReport(await buildReport(run.id));
      setBlocked(null);
      setBuilt(true);
      setStale(false);
      const d = await makeDrafts(run.id);
      setDrafts(d);
      setSelected(d[0]?.id ?? null);
      recheckFresh();
    });
  };

  // 메일을 만든 뒤 자료가 바뀜: 서버 문구 + [메일 다시 만들기] (①·② 어느 단계에서도 보이게)
  const remakeBox = mailStale && fresh ? (
    <div role="status" style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", margin: "0 0 12px",
      padding: "10px 14px", borderRadius: 10, border: `1px solid ${color.warning}`, background: "#fff7ed" }}>
      <span style={{ color: color.warning, fontWeight: 600, fontSize: 13 }}>⚠ {fresh.message}</span>
      <button type="button" className="primary" disabled={busy || blocked !== null} onClick={remakeMail}>
        {TEXT.remake}
      </button>
      <span style={{ color: color.muted, fontSize: 12 }}>{TEXT.remakeNote}</span>
    </div>
  ) : null;

  const names = { ...savedNames, ...(report?.customer_names ?? {}) };
  const counts = { draft: 0, approved: 0, sent: 0 };
  drafts.forEach((d) => { counts[d.status] += 1; });
  const current = drafts.find((d) => d.id === selected) ?? null;
  const hasCurrent = current !== null;
  useEffect(() => {
    if (!hasCurrent) setDirty(false); // 본문이 없으면 저장 안 한 수정도 없다
  }, [hasCurrent]);
  useEffect(() => {
    if (step !== "draft") setDirty(false); // 본문은 ② 단계에만 있다
  }, [step]);

  return (
    <>
      <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 12 }}>
        {step === "draft" && (
          <button type="button" className="primary" disabled={busy || blocked !== null} onClick={remakeMail}>{TEXT.drafts}</button>
        )}
        <span style={{ marginLeft: "auto", color: color.muted }}>
          상태: 초안 {counts.draft} · 승인 {counts.approved} · 발송 {counts.sent}
        </span>
      </div>
      {blocked !== null && (
        <BlockedNotice message={blocked} busy={busy} onRecheck={() => void act(checkReady)} />
      )}
      {error && <ErrorState message={error} />}

      {step === "report" && (
        <>
          {/* 메일 섹션 순서 (끌어서 바꾸기) → 보고서에 넣을 글: 법령 재안내 → 오늘의 팁 */}
          <SectionOrderPanel runId={run.id} counts={preCounts} onSaved={changed} />
          <ReannouncePanel runId={run.id} hasNewLaw={report ? report.report.section2_items.length > 0 : null}
            droppedThisWeek={dropped.includes("law")} onSaved={changed} />
          <TipPanel runId={run.id} droppedThisWeek={dropped.includes("tip")} onSaved={changed} />
          {/* 다 정한 뒤 조립 (12/9 KHW): 처음은 [보고서 조립], 이미 있으면 [보고서 재조립] */}
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", margin: "4px 0 14px" }}>
            <button type="button" className="primary" disabled={busy || blocked !== null} onClick={() => void assemble()}>
              {built || report ? TEXT.rebuild : TEXT.report}
            </button>
            {/* 메일까지 만든 뒤 자료가 바뀌었으면 '바뀐 내용 있음' 자리에 서버 문구 + [메일 다시 만들기] (12/11 HS) */}
            {mailStale ? null : stale && (built || report) ? (
              <span style={{ color: color.warning, fontWeight: 600, fontSize: 13 }}>{TEXT.stale}</span>
            ) : (
              <span style={{ color: color.muted, fontSize: 13 }}>{TEXT.buildHint}</span>
            )}
          </div>
          {remakeBox}
          {report && stale && <p style={{ margin: "0 0 6px", color: color.warning, fontSize: 13 }}>{TEXT.stalePreview}</p>}
          {report ? <ReportPreview report={report} run={run} /> : <p style={{ color: color.muted }}>{TEXT.reportHint}</p>}
          <NextLink href="/drafts/?step=draft" label={TEXT.nextDraft} />
        </>
      )}

      {step === "draft" && (
        <>
          {remakeBox}
          <p style={{ color: color.muted, marginTop: 0 }}>{TEXT.draftHint}</p>
          {drafts.length === 0 ? (
            <EmptyState message={TEXT.empty} />
          ) : (
            <div style={{ display: "flex", gap: 16 }}>
              <DraftList drafts={drafts} names={names} selected={selected} onSelect={selectDraft} />
              {current && (
                <div style={{ flex: 1, minWidth: 0 }}>
                  <CurrentMail name={draftName(current, names)} />
                  <DraftEditor key={current.id} draft={current} onSaved={load} onDirtyChange={setDirty} />
                  <SendPanel draft={current} />
                  <HistoryPanel draft={current} dirty={dirty} onRestored={load} />
                </div>
              )}
            </div>
          )}
          <StaffMailHistory />
        </>
      )}

    </>
  );
}

/** ?step=을 읽는다. useSearchParams라서 Suspense 안에서 쓴다 (정적 export).
 *  ?step=이 없으면 시작 단계를 서버 상태로 정한다 (12/11 HS: 보고서 자동 생성 탭에서 메일까지 만들었으면 바로 ②).
 *  - 현황 상태(/runs/{id}/status)의 current.b2가 "report"가 아니면(보고서 조립 끝남) 또는 메일이 이미 있으면 ②
 *  - 아니면 ①. 상태·메일을 못 읽으면 ①(예전 기본값)
 *  정한 단계는 주소에 ?step=으로 붙여(replace) 단계 바(StepBar)도 같은 단계를 가리키게 한다. ?draft=는 그대로 둔다. */
function StepBody({ run }: { run: Run }) {
  const params = useSearchParams();
  const router = useRouter();
  const raw = params.get("step");
  // 예전 ③ 승인·복사 주소(?step=send)는 합친 ②로 연다 (12/8)
  const fixed: Step | null = raw === "send" ? "draft" : STEP_KEYS.find((k) => k === raw) ?? null;
  const query = params.toString();

  useEffect(() => {
    if (fixed !== null) return;
    let alive = true;
    void Promise.allSettled([getRunStatus(run.id), getDrafts(run.id)]).then(([status, drafts]) => {
      if (!alive) return;
      const reportDone = status.status === "fulfilled" && status.value.current.b2 !== "report";
      const hasDrafts = drafts.status === "fulfilled" && drafts.value.length > 0;
      const next: Step = reportDone || hasDrafts ? "draft" : "report";
      const q = new URLSearchParams(query);
      q.set("step", next);
      router.replace(`/drafts/?${q.toString()}`);
    });
    return () => {
      alive = false;
    };
  }, [fixed, run.id, query, router]);

  if (fixed === null) return <p style={{ color: color.muted }}>{TEXT.pickingStep}</p>;
  const draft = Number(params.get("draft"));
  return <Body run={run} step={fixed} initialDraft={Number.isInteger(draft) && draft > 0 ? draft : null} />;
}

export default function DraftsPage() {
  return <RunGate title={TEXT.title}>
      {(run) => (
        <Suspense fallback={null}>
          <StepBody run={run} />
        </Suspense>
      )}
    </RunGate>;
}
