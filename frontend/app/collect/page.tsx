"use client";
// 자료 선별·고객사 매칭 (B1-01~11, LSH). 12-10 A안 배치:
//   맨 위 얇은 줄: 주차·기간 · 상태 · [자동 수집·분석] (자료 수집 → 선별·고객사 매칭 → 법령)
//   왼쪽 크게: 이번 주 항목(ReviewBoard) — 판정·고객사를 바로 고친다. ✔ 관련만 메일 탭으로
//   오른쪽: 우리 고객사(목록·이번 주 건수·추가·수정). 이름을 누르면 그 고객사 소식 팝업
//   맨 아래 접기: 담당자용 도구(자료 올리기)

import Link from "next/link";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { ErrorState } from "../../components/ui/ErrorState";
import { Loading } from "../../components/ui/Loading";
import { color, space } from "../../components/ui/tokens";
import { analyze, rejudge } from "../../lib/api/b1/classify";
import { collect, getFreshness, getItems, getSourceStatus } from "../../lib/api/b1/collect";
import { buildSummaries, fetchLaw, getLaw, getLawMatches, getLawTargets, getSummaries } from "../../lib/api/b1/law";
import { getMatches } from "../../lib/api/b1/match";
import { getCustomers, getSources } from "../../lib/api/b1/settings";
import { createRun, getLatestRun } from "../../lib/api/core";
import { useCurrentRun } from "../../lib/hooks/useCurrentRun";
import { useRunStatus } from "../../components/ui/RunStatusContext";
import type { AiSummary, CustomerSetting, OneClickData } from "../../lib/types/b1";
import type { Run } from "../../lib/types/core";
import { CustomerListBox, type WeekCounts } from "./_components/CustomerListBox";
import { CrossCheckBox } from "./_components/CrossCheckBox";
import { CustomerPopupGate } from "./_components/CustomerPopup";
import { countByCustomer, CustomerSummary } from "./_components/CustomerSummary";
import { Modal } from "./_components/Modal";
import { HelpTip } from "./_components/HelpTip";
import { buildLines } from "./_components/OneClickResult";
import { LockedContext } from "./_components/locked";
import { ReviewBoard } from "./_components/ReviewBoard";
import { SourceStatus } from "./_components/SourceStatus";
import { UploadPanel } from "./_components/UploadPanel";
import { showToast } from "./_components/Toast";

const TEXT = {
  rejudged: (n: number) => `✔ 고객사 설정을 이번 주 판단에 반영했습니다${n ? ` (판단이 바뀐 항목 ${n}건)` : " (바뀐 항목 없음)"}`,
  rejudgeFailed: "✖ 고객사 설정은 저장했지만 이번 주 판단을 다시 하지 못했습니다. 화면을 새로 고쳐 주세요.",
  title: "자료 선별·고객사 매칭",
  selectHelp: [
    "[자동 수집·분석]을 누르면 아래 단계를 차례로 진행해요.",
    "① 자료 수집: 공식 API로 받고, API가 없는 정보마루·식약처·경인청 게시판은 화면을 읽어서 가져와요. 받지 못한 출처는 맨 아래 [자료 올리기]로 넣어요.",
    "② 선별: 순서형 규칙(Q1~Q4)으로 관련·무관·검토 필요를 나눠요.",
    "③ 고객사 매칭: 같은 제조사 → HS 코드 → 원산지+식품유형 → 식품유형 순서로 관련 고객사를 찾아요.",
    "③-2 AI 교차검증: 규칙이 확정 못 한 정보(△·✖)를 OpenAI와 Claude가 따로 본문을 보고 판단해요. 둘이 다르면 한 번 다시 묻고, 그래도 다르면 '검토 필요'로 둬요. 둘 다 무관이면 무관으로 내려요. 확정(✔)과 담당자가 고친 값은 건드리지 않아요.",
    "④ 법령 확인: 법제처에서 이번 주에 공포·고시된 개정을 가져와요.",
  ],
  period: (r: Run) => `${r.shown_start} ~ ${r.shown_end} (수집 ${r.period_start} ~ ${r.period_end})`,
  stepNow: ["자료 수집 중", "선별·고객사 매칭·AI 교차검증 중", "법령 확인 중", "결과 정리 중"],
  source: (name: string, i: number, n: number) => ` · ${name} (${i}/${n})`,
  failedSoFar: (n: number) => `⚠ ${n}곳 실패`,
  doneLine: (failed: number) => (failed ? `수집·분석 완료 · ⚠ 실패 ${failed}곳` : "✔ 수집·분석 완료"),
  sourcesOpen: "출처 ▾",
  sourcesClose: "출처 ▴",
  runAll: "자동 수집·분석",
  rerun: "다시 수집·분석",
  // 마감한 주는 보낸 메일 내용이 바뀌지 않게 수집하지 않는다 (12/7 주차 마감)
  closed: "🔒 마감한 주차예요. 보기만 할 수 있어요. 고치려면 이번 주 현황에서 [마감 풀기]를 해 주세요.",
  aiNote: "AI 결과 · 담당자 확인 전",
  notRun: "아직 실행 전",
  failedSources: "수집 실패 → 맨 아래 [자료 올리기]로 넣어 주세요",
  // 법제처는 자료 올리기로 대신할 수 없다: 등록한 인터넷(공인 IP)에서 다시 받아야 한다 (12-12 KHW)
  failedLaw: "법제처 수집 실패 → 등록 IP·OC를 확인한 뒤 [다시 수집·분석]을 눌러 주세요",
  details: "담당자용 도구 (자료 올리기)",
  analyzing: "분석하는 중…",
  analyzed: (t: number, r: number, v: number, i: number, cc?: string) =>
    `올린 자료까지 분석했습니다: 전체 ${t} · 관련 ${r} · 검토 필요 ${v} · 무관 ${i}${cc ? ` · ${cc}` : ""}`,
  custTitle: "👥 고객사별 이번 주 소식",
  reviewTitle: "📝 이번 주 항목",
  needRun: "위 [▶ 자동 수집·분석]을 누르면 이번 주 항목이 여기에 나와요.",
  unknownError: "처리 중 오류가 났습니다",
  // 12/11 KHS: 메일을 만든 뒤 여기서 고치면 메일은 저절로 다시 만들지 않는다. 담당자가 버튼을 누른다.
  staleHead: "⚠ 자료가 바뀌었어요. 메일에 넣으려면 ",
  staleAuto: "[보고서 자동 생성 → 메일 다시 만들기]",
  staleOr: " 또는 ",
  staleDrafts: "[보고서·메일 → 메일 만들기]",
  staleTail: "를 눌러 주세요.",
};

// 담당자용 도구: 자료 올리기만 남긴다(12-03). 올리면 바로 분석해서 위쪽 보드에 반영한다.
function UploadTool({ run, onChanged }: { run: Run; onChanged: () => void }) {
  const [msg, setMsg] = useState<string | null>(null);

  async function uploaded(m: string) {
    setMsg(`${m.split(".")[0]}. ${TEXT.analyzing}`);
    try {
      const r = await analyze(run.id);
      setMsg(TEXT.analyzed(r.total, r.relevant, r.review_needed, r.irrelevant, r.cross_check));
      onChanged();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : TEXT.unknownError);
    }
  }

  return (
    <>
      <UploadPanel runId={run.id} onDone={(m) => void uploaded(m)} />
      {msg && <p style={{ color: color.muted }}>{msg}</p>}
    </>
  );
}

type View =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ok"; data: OneClickData };

/** 수집·분석 진행 (12-08). step 0~3 = TEXT.stepNow. pct = 막대 0~100 */
type Progress = { step: number; pct: number; note: string; failed: number };
// 막대 비율: 출처 수집과 AI 교차검증(30건에 1분 남짓)이 오래 걸려서 넓게 잡는다 (대략값)
const SPAN = { collect: [0, 45], analyze: [45, 88], law: [88, 97], read: [97, 100] } as const;

async function runAll(
  current: Run | null,
  onProgress: (p: Progress) => void = () => undefined,
): Promise<{ run: Run; data: OneClickData; crossCheck: string }> {
  // ① 열린 주차에만 수집한다 (12-07 KHW 요청). 수집 버튼은 새 주차를 만들지 않는다.
  //    주차는 "메일 발송 → 마감"으로만 다음 주가 열린다(core, KHW). 그래서 월요일 발송 전에 눌러도
  //    지난주에, 마감 뒤에 누르면 이번 주에 들어간다. 주차가 하나도 없을 때(처음 쓸 때)만 새로 만든다.
  const run = current ?? (await getLatestRun()) ?? (await createRun());
  // ② 수집: sources.json에서 켜져 있고 수동이 아닌 출처만 (법령은 ④에서)
  const settings = await getSources();
  const names = new Map(settings.map((s) => [s.id, s.name]));
  const ids = settings.filter((s) => s.enabled && s.mode !== "manual" && s.id !== "law_api").map((s) => s.id);
  // 출처를 하나씩 부른다 (12-08): 어느 출처를 읽는 중인지, 몇 곳 남았는지 막대로 보인다.
  // 서버도 원래 출처를 차례로 읽으므로 걸리는 시간은 거의 같다. 한 곳이 실패해도 다음 출처로 간다.
  const collected: Awaited<ReturnType<typeof collect>> = [];
  let failedCount = 0;
  for (const [i, id] of ids.entries()) {
    const [lo, hi] = SPAN.collect;
    onProgress({
      step: 0,
      pct: lo + ((hi - lo) * i) / ids.length,
      note: TEXT.source(names.get(id) ?? id, i + 1, ids.length),
      failed: failedCount,
    });
    const res = await collect(run.id, [id]);
    collected.push(...res);
    failedCount += res.filter((c) => c.status === "failed").length;
  }
  // ② 선별 → 추출 → 고객사 판단 → AI 교차검증 (서버 한 번)
  onProgress({ step: 1, pct: SPAN.analyze[0], note: "", failed: failedCount });
  const analyzed = await analyze(run.id);
  // ③ 법령 개정
  onProgress({ step: 2, pct: SPAN.law[0], note: "", failed: failedCount });
  const law = await fetchLaw(run.id);
  // 결과 읽기
  onProgress({ step: 3, pct: SPAN.read[0], note: "", failed: failedCount + (law.failed ? 1 : 0) }); // 완료 줄과 같은 기준
  // 법제처 실패는 여기 넣지 않는다: 서버가 출처 상태(law_api 줄)에 남기고 RunBar가 따로 안내한다 (12-12)
  const failed = collected
    .filter((c) => c.status === "failed")
    .map((c) => `${names.get(c.source) ?? c.source}(${c.message})`);
  return { run, data: await readResults(run, failed), crossCheck: analyzed.cross_check ?? "" };
}

// 로컬 DB에 저장된 결과 읽기 (수집·분석은 다시 하지 않는다).
async function readResults(run: Run, failed: string[]): Promise<OneClickData> {
  const [items, matches, laws, lawMatches, lawTargets, customers, sources] = await Promise.all([
    getItems(run.id),
    getMatches(run.id),
    getLaw(run.id),
    getLawMatches(run.id).catch(() => []), // 못 읽으면 법령은 모두 '관련 고객사 없음'으로 보인다
    getLawTargets(run.id).catch(() => ({})),
    getCustomers(),
    getSourceStatus(run.id),
  ]);
  return { items, matches, laws, lawMatches, lawTargets, customers, failed, sources };
}

// 화면을 다시 열었을 때: 이번 실행에 이미 결과가 있으면 그대로 '완료'로 보여 준다.
// 12/11 KHS: 보고서 자동 생성 탭에서 돌린 수집·분석도 같은 회차·같은 DB라서 여기서 그대로 보인다.
// 실패 출처는 저장된 출처별 상태(GET /sources)에서 다시 센다.
async function loadSaved(run: Run): Promise<OneClickData | null> {
  const data = await readResults(run, []);
  if (data.items.length === 0 && data.laws.length === 0) return null;
  const failed = data.sources
    .filter((s) => s.status === "failed" && s.source !== "law_api") // 법제처는 RunBar가 따로 안내
    .map((s) => `${s.name}(${s.message})`);
  return { ...data, failed };
}

/** 메일을 만든 뒤 자료가 바뀌었으면 안내 줄 (12/11 KHS). API가 아직 없거나 실패하면 띄우지 않는다. */
function StaleLine() {
  return (
    <p role="status" style={{ color: color.warning, border: `1px solid ${color.warning}`, borderRadius: 8, padding: space.sm, margin: `0 0 ${space.md}px`, fontWeight: 700 }}>
      {TEXT.staleHead}
      <Link href="/auto-report/">{TEXT.staleAuto}</Link>
      {TEXT.staleOr}
      <Link href="/drafts/?step=draft">{TEXT.staleDrafts}</Link>
      {TEXT.staleTail}
    </p>
  );
}

function errorText(e: unknown): string {
  return e instanceof Error ? e.message : TEXT.unknownError;
}

/** 맨 위 얇은 수집 줄 (12-10 A안): 주차·기간 · 상태 · [자동 수집·분석]. 진행 중에만 막대가 보인다. */
function RunBar({
  run,
  view,
  onRun,
  progress,
  crossMsg,
}: {
  run: Run | null;
  view: View;
  onRun: () => void;
  progress: Progress | null;
  crossMsg: string;
}) {
  const [showSources, setShowSources] = useState(false);
  const done = view.kind === "ok";
  const failed = done ? view.data.failed : [];
  const sources = done ? view.data.sources : [];
  const lawFailed = sources.find((s) => s.source === "law_api" && s.status === "failed");
  const failedCount = failed.length + (lawFailed ? 1 : 0);
  return (
    <section
      style={{
        display: "grid",
        gap: space.xs,
        padding: `${space.sm}px ${space.md}px`,
        background: color.card,
        border: `1px solid ${color.border}`,
        borderRadius: 12,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: space.sm, flexWrap: "wrap" }}>
        <strong>🔎 {run ? run.week_label : TEXT.notRun}</strong>
        {/* 표기는 월~금(서버 shown_*), 실제 수집은 지난 마감 다음 날~마감일 (core/period.py) */}
        {run && <small style={{ color: color.muted }}>{TEXT.period(run)}</small>}
        <HelpTip lines={TEXT.selectHelp} width={400} />
        <small style={{ marginLeft: "auto", fontWeight: 700, color: failedCount ? color.warning : progress ? color.primary : color.success }}>
          {progress
            ? `${Math.round(progress.pct)}% · ${TEXT.stepNow[progress.step]}${progress.note}`
            : done
              ? TEXT.doneLine(failedCount)
              : ""}
          {progress && progress.failed > 0 && <span style={{ color: color.warning }}> · {TEXT.failedSoFar(progress.failed)}</span>}
        </small>
        {sources.length > 0 && (
          <button type="button" aria-expanded={showSources} onClick={() => setShowSources((v) => !v)} style={{ fontSize: 12, padding: "2px 8px" }}>
            {showSources ? TEXT.sourcesClose : TEXT.sourcesOpen}
          </button>
        )}
        <button type="button" className="primary" disabled={view.kind === "loading" || !!run?.closed_at} onClick={onRun}>
          ▶ {done ? TEXT.rerun : TEXT.runAll}
        </button>
      </div>
      {progress && (
        <div
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(progress.pct)}
          style={{ height: 6, borderRadius: 3, background: color.border, overflow: "hidden" }}
        >
          <div style={{ width: `${progress.pct}%`, height: "100%", background: color.primary, transition: "width .4s ease" }} />
        </div>
      )}
      {failed.length > 0 && (
        <small style={{ color: color.warning }}>
          ⚠ {TEXT.failedSources}: {failed.join(", ")}
        </small>
      )}
      {lawFailed && (
        <small style={{ color: color.warning }}>
          ⚠ {TEXT.failedLaw} ({lawFailed.message})
        </small>
      )}
      {showSources && <SourceStatus rows={sources} compact />}
      {run && view.kind === "ok" && <CrossCheckBox runId={run.id} data={view.data} message={crossMsg} />}
      {view.kind === "loading" && !progress && <Loading />}
      {view.kind === "error" && <ErrorState message={view.message} onRetry={onRun} />}
      {run?.closed_at && <small style={{ color: color.muted }}>{TEXT.closed}</small>}
    </section>
  );
}

const PANEL = {
  padding: space.md,
  background: color.card,
  border: `1px solid ${color.border}`,
  borderRadius: 12,
} as const;

export default function CollectPage() {
  // 맨 위 줄 드롭다운에서 고른 주차 (기본은 최신 주차, 12/7 KHW RunStatusContext). 다른 탭과 같은 주차를 본다.
  const current = useCurrentRun();
  const { reload: reloadStatus } = useRunStatus();
  const picked = useRef<Run | null>(null);
  picked.current = current.kind === "ok" ? current.run : null;
  // 주차가 바뀔 때만 다시 읽는다 (현황을 새로 읽어 run 객체만 바뀐 때는 그대로)
  const pickedId = picked.current?.id ?? null;
  const noRun = current.kind === "none";
  const [run, setRun] = useState<Run | null>(null);
  const [view, setView] = useState<View>({ kind: "idle" });
  const [progress, setProgress] = useState<Progress | null>(null); // 수집·분석 진행 막대 (12-08)
  const [customers, setCustomers] = useState<CustomerSetting[]>([]);
  const [detailsKey, setDetailsKey] = useState(0);
  const [summaries, setSummaries] = useState<Record<string, AiSummary>>({});
  const [summarizing, setSummarizing] = useState(false);
  const [pickCustomer, setPickCustomer] = useState(""); // 고객사 이름을 눌러 연 고객사별 요약 팝업
  const [judgeErr, setJudgeErr] = useState(""); // 고객사 목록을 못 읽어 다시 판단을 멈춤 (12-09)
  const [stale, setStale] = useState(false); // 메일을 만든 뒤 자료가 바뀜 (12/11 KHS)
  const [crossMsg, setCrossMsg] = useState(""); // 방금 분석의 AI 교차검증 한 줄 (12-12)
  const closePopup = useCallback(() => setPickCustomer(""), []);

  const checkFresh = useCallback(async (runId: number) => {
    const f = await getFreshness(runId).catch(() => null);
    setStale(!!f?.stale);
  }, []);

  // 법령·공문 AI 요약: 저장된 것 먼저 보이고, 없는 것만 뒤에서 만든다(시간 걸림)
  const loadSummaries = useCallback(async (runId: number) => {
    setSummaries(await getSummaries(runId).catch(() => ({})));
    setSummarizing(true);
    try {
      setSummaries(await buildSummaries(runId));
      // 새 요약의 대상 제품으로 법령 판정·고객사 후보가 바뀔 수 있어 같이 다시 읽는다 (12-09)
      const [lawTargets, lawMatches] = await Promise.all([getLawTargets(runId), getLawMatches(runId)]);
      setView((v) => (v.kind === "ok" ? { ...v, data: { ...v.data, lawTargets, lawMatches } } : v));
    } catch {
      // 요약 실패는 원문 보기로 대신한다
    } finally {
      setSummarizing(false);
    }
  }, []);

  useEffect(() => {
    if (pickedId === null && !noRun) return; // 주차 목록을 읽는 중
    let alive = true;
    (async () => {
      const r = picked.current;
      const cs = await getCustomers();
      if (!alive) return;
      setRun(r);
      setCustomers(cs);
      setView({ kind: "idle" });
      setStale(false);
      if (!r) return;
      // 분석을 다시 누르지 않아도 지금 고객사 설정·판단 규칙으로 다시 판단 (LLM 분류는 다시 안 함)
      setView({ kind: "loading" });
      setJudgeErr("");
      await rejudge(r.id).catch((e: unknown) => setJudgeErr(errorText(e)));
      const saved = await loadSaved(r);
      if (!alive) return;
      if (!saved) {
        setView({ kind: "idle" });
        return;
      }
      setView({ kind: "ok", data: saved });
      void loadSummaries(r.id);
      void checkFresh(r.id);
    })().catch((e: unknown) => {
      if (alive) setView({ kind: "error", message: errorText(e) });
    });
    return () => {
      alive = false;
    };
  }, [loadSummaries, checkFresh, pickedId, noRun]);

  async function onRun() {
    setView({ kind: "loading" });
    setProgress({ step: 0, pct: 0, note: "", failed: 0 });
    try {
      const res = await runAll(run, setProgress);
      setRun(res.run);
      void reloadStatus(); // 단계 바·현황 숫자도 새로
      setCustomers(res.data.customers);
      setView({ kind: "ok", data: res.data });
      setDetailsKey((k) => k + 1);
      setCrossMsg(res.crossCheck);
      if (res.crossCheck) showToast(res.crossCheck);
      void loadSummaries(res.run.id);
      void checkFresh(res.run.id);
    } catch (e) {
      setView({ kind: "error", message: errorText(e) });
    } finally {
      setProgress(null); // 끝나면 막대는 사라지고 단계는 모두 ✔ (오류면 오류 상자)
    }
  }

  // 아래 "담당자용 자세히 보기"에서 고친 뒤 보드를 다시 불러온다
  async function refreshBoard(): Promise<void> {
    if (!run) return;
    try {
      const saved = await loadSaved(run);
      if (saved) setView({ kind: "ok", data: saved });
      void reloadStatus(); // 12-09: 사이드바·단계 바의 검토 필요 숫자도 새로
      void loadSummaries(run.id); // 무관 → 관련으로 바뀐 공문은 새로 요약
      void checkFresh(run.id); // 관련/무관·고객사·추출 칸·법령을 고쳤으면 메일 다시 만들기 안내
    } catch (e) {
      setView({ kind: "error", message: errorText(e) });
    }
  }

  // 고객사 등록·키워드를 바꾸면: 고객사 목록 → 새 기준으로 다시 판단 → 보드 다시 읽기
  async function customersChanged(): Promise<void> {
    setCustomers(await getCustomers().catch(() => customers));
    if (!run || view.kind !== "ok") return;
    let why = "";
    const res = await rejudge(run.id).catch((e: unknown) => {
      why = errorText(e);
      return null;
    });
    setJudgeErr(why);
    await refreshBoard();
    // 12-09: 고객사 설정 저장 → 이번 주 판단을 바로 다시 했다는 것을 확실히 알린다
    showToast(res ? TEXT.rejudged(res.changed) : why || TEXT.rejudgeFailed);
  }

  const ready = view.kind === "ok";
  const data = view.kind === "ok" ? view.data : null;
  const lines = data ? buildLines(data).lines : [];
  // 우리 고객사 칸의 이번 주 건수 (12-10 A안: 고객사별 요약 상자를 목록 안 숫자로 합침)
  const counts: WeekCounts = data
    ? Object.fromEntries(countByCustomer(customers, lines).map((x) => [x.c.customer_id, { sure: x.sure, maybe: x.maybe }]))
    : null;

  const locked = !!run?.closed_at; // 마감한 주차: 고치는 버튼 잠금 (12-10, _components/locked.ts)
  return (
    <LockedContext.Provider value={locked}>
      <h1 style={{ margin: `0 0 ${space.md}px`, fontSize: 22 }}>{TEXT.title}</h1>
      {judgeErr && (
        <p role="alert" style={{ color: color.danger, border: `1px solid ${color.danger}`, borderRadius: 8, padding: space.sm, margin: `0 0 ${space.md}px`, fontWeight: 700 }}>
          ✖ {judgeErr}
        </p>
      )}
      {stale && <StaleLine />}
      <Suspense fallback={null}>
        <CustomerPopupGate customers={customers} onChanged={() => void customersChanged()} />
      </Suspense>
      <RunBar run={run} view={view} onRun={onRun} progress={progress} crossMsg={crossMsg} />

      {/* 넓으면 왼쪽 이번 주 항목(크게) | 오른쪽 고객사, 좁으면 위아래로 */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: space.lg, alignItems: "flex-start", marginTop: space.md }}>
        <section style={{ ...PANEL, flex: "999 1 560px", minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "baseline", gap: space.sm, marginBottom: space.sm }}>
            <strong style={{ fontSize: 16 }}>{TEXT.reviewTitle}</strong>
            {ready && <small style={{ color: color.muted }}>{TEXT.aiNote}</small>}
          </div>
          {locked && ready && <p style={{ margin: `0 0 ${space.sm}px`, color: color.muted, fontWeight: 700 }}>{TEXT.closed}</p>}
          {run && data ? (
            <ReviewBoard data={data} run={run} onChanged={refreshBoard} summaries={summaries} summarizing={summarizing} bare />
          ) : (
            <p style={{ margin: 0, padding: `${space.lg}px 0`, color: color.muted, textAlign: "center" }}>{TEXT.needRun}</p>
          )}
        </section>
        <div style={{ flex: "1 1 300px", minWidth: 0 }}>
          <CustomerListBox customers={customers} counts={counts} onChanged={() => void customersChanged()} onPick={setPickCustomer} />
        </div>
      </div>

      {pickCustomer && (
        <Modal title={TEXT.custTitle} onClose={closePopup}>
          <CustomerSummary customers={customers} lines={lines} ready={ready} initial={pickCustomer} bare />
        </Modal>
      )}

      {run && (
        <details style={{ marginTop: space.lg }}>
          <summary style={{ color: color.muted }}>{TEXT.details}</summary>
          <div style={{ marginTop: space.md }}>
            <UploadTool key={detailsKey} run={run} onChanged={() => void refreshBoard()} />
          </div>
        </details>
      )}
    </LockedContext.Provider>
  );
}
