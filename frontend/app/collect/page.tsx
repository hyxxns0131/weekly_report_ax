"use client";
// 수집·선별 (B1-01~11, LSH). 위에서 아래로 일하는 순서대로 둔다 (12-03 PR D):
//   ① 수집·분석: 출처 수집 → 수입식품 선별 → 고객사 찾기를 한 번에
//   ② 확인·수정: 항목 카드에서 판정(관련·검토 필요·무관)과 고객사(추가·제외)를 고친다 (ReviewBoard)
//   ③ 보고서·메일(/drafts)로: ✔ 관련 항목과 기간 안 법령만 넘어간다
//   고객사별 요약 카드(보기 전용) · 담당자용 도구(업로드·출처 상태·분류 표)는 그 아래.

import Link from "next/link";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { ErrorState } from "../../components/ui/ErrorState";
import { Loading } from "../../components/ui/Loading";
import { color, space } from "../../components/ui/tokens";
import { analyze, rejudge } from "../../lib/api/b1/classify";
import { collect, getItems, getSourceStatus } from "../../lib/api/b1/collect";
import { buildSummaries, fetchLaw, getLaw, getLawMatches, getLawTargets, getReannounceAllowed, getSummaries } from "../../lib/api/b1/law";
import { getMatches } from "../../lib/api/b1/match";
import { getCustomers, getSources } from "../../lib/api/b1/settings";
import { createRun, getLatestRun } from "../../lib/api/core";
import { useCurrentRun } from "../../lib/hooks/useCurrentRun";
import { useRunStatus } from "../../components/ui/RunStatusContext";
import type { AiSummary, CustomerSetting, OneClickData } from "../../lib/types/b1";
import type { Run } from "../../lib/types/core";
import { BoardCard, CARD_HEIGHT, CARD_WIDTH, InnerBox } from "./_components/BoardCard";
import { CUSTOMER_PARAM, CustomerPopupGate } from "./_components/CustomerPopup";
import { countByCustomer, CustomerSummary } from "./_components/CustomerSummary";
import { customerLabel } from "./_components/customerLabel";
import { Modal } from "./_components/Modal";
import { HelpTip } from "./_components/HelpTip";
import { buildLines } from "./_components/OneClickResult";
import { LockedContext } from "./_components/locked";
import { GoDrafts, lawCounts, ReviewBoard, reviewCounts } from "./_components/ReviewBoard";
import { SourceStatus } from "./_components/SourceStatus";
import { UploadPanel } from "./_components/UploadPanel";
import { showToast } from "./_components/Toast";

const TEXT = {
  rejudged: (n: number) => `✔ 고객사 설정을 이번 주 판단에 반영했습니다${n ? ` (판단이 바뀐 항목 ${n}건)` : " (바뀐 항목 없음)"}`,
  rejudgeFailed: "✖ 고객사 설정은 저장했지만 이번 주 판단을 다시 하지 못했습니다. 화면을 새로 고쳐 주세요.",
  title: "수집·선별",
  customerKeywords: "🏢 고객사 관리",
  selectTag: "① 수집·분석",
  selectTitle: "이번 주 자료 모으기",
  selectDesc: "출처에서 이번 주 소식을 모으고, 수입식품 관련만 고른 뒤, 규칙대로 관련 고객사를 찾습니다.",
  selectHelp: [
    "① 출처 수집: 공식 Open API, API가 없는 정보마루·식약처·경인청 게시판은 화면 읽기. 못 받은 출처는 수동 업로드",
    "② 선별: 순서형 규칙 Q1~Q4로 관련·무관·검토 필요. 이어서",
    "  고객사 찾기: 같은 제조사 → HS 코드 → 원산지+식품유형 → 식품유형만",
    "③ 법령 확인: 법제처에서 이번 보고 기간 전후로 시행된 개정을 가져옵니다",
  ],
  // 실제로 서버를 부르는 순서 그대로 (12-08 진행 막대). 선별과 고객사 찾기는 한 번의 요청(analyze)이다.
  steps: ["① 출처 수집", "② 선별·고객사 찾기", "③ 법령 확인"],
  stepNow: ["출처 수집 중", "선별·고객사 찾는 중", "법령 확인 중", "결과 정리 중"],
  source: (name: string, i: number, n: number) => ` · ${name} (${i}/${n})`,
  failedSoFar: (n: number) => `⚠ ${n}곳 실패`,
  runAll: "이번 주 자동 수집·분석",
  rerun: "다시 수집·분석",
  // 마감한 주는 보낸 메일 내용이 바뀌지 않게 수집하지 않는다 (12/7 주차 마감)
  closed: "🔒 마감한 주차예요. 보기만 할 수 있어요. 고치려면 이번 주 현황에서 [마감 풀기]를 해 주세요.",
  aiNote: "AI 결과 · 담당자 확인 전",
  notRun: "아직 실행 전",
  failedSources: "수집 실패 출처",
  details: "담당자용 도구 (자료 올리기)",
  analyzing: "분석하는 중…",
  analyzed: (t: number, r: number, v: number, i: number) => `올린 자료까지 분석했습니다: 전체 ${t} · 관련 ${r} · 검토 필요 ${v} · 무관 ${i}`,
  lawSource: "법제처",
  open: "확인하기",
  custTag: "고객사별 요약",
  custCard: "고객사별 요약",
  custTitle: "👥 고객사별 요약",
  custDesc: (n: number) => `관련 소식이 있는 고객사 ${n}곳 · 보기 전용`,
  custLine: (name: string, sure: number, maybe: number) => `${name} — 관련 ${sure} · 검토 필요 ${maybe}`,
  custMore: (n: number) => `외 ${n}곳`,
  custNone: "이번 주 연결된 고객사가 없습니다.",
  reviewTag: "② 확인·수정",
  reviewCard: "이번 주 항목 확인하기",
  reviewTitle: "📝 이번 주 항목 확인하기",
  reviewDesc: "관련·검토 필요·무관을 확인하고 고칩니다. ✔ 관련만 메일 탭으로 넘어갑니다.",
  count: { relevant: "✔ 관련", review: "△ 검토 필요", irrelevant: "✖ 무관", laws: "📜 법령(메일로)" },
  left: (n: number, laws: number) =>
    [n ? `검토 필요 ${n}건을 관련/무관으로` : "", laws ? `법령 ${laws}건 확인 전 → [확인]` : ""].filter(Boolean).join(" · ") +
    " 정해야 메일 탭으로 넘어갑니다",
  allDone: "✔ 확인할 항목 없음 · 메일 탭으로 넘어갈 수 있습니다",
  needRun: "① 수집·분석을 실행하면 여기에 정리됩니다.",
  unknownError: "처리 중 오류가 났습니다",
};

// 담당자용 도구: 자료 올리기만 남긴다(12-03). 올리면 바로 분석해서 위쪽 보드에 반영한다.
function UploadTool({ run, onChanged }: { run: Run; onChanged: () => void }) {
  const [msg, setMsg] = useState<string | null>(null);

  async function uploaded(m: string) {
    setMsg(`${m.split(".")[0]}. ${TEXT.analyzing}`);
    try {
      const r = await analyze(run.id);
      setMsg(TEXT.analyzed(r.total, r.relevant, r.review_needed, r.irrelevant));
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

const GRID = {
  display: "grid",
  // 화면이 넓으면 카드가 넓어지고, 좁으면 한 줄에 하나 (글자가 잘리지 않게)
  gridTemplateColumns: `repeat(auto-fill, minmax(min(100%, ${CARD_WIDTH}px), 1fr))`,
  columnGap: 32,
  rowGap: 32,
  padding: space.lg,
  background: color.background,
  border: `1px solid ${color.border}`,
  borderRadius: 16,
  width: "100%",
  boxSizing: "border-box",
} as const;

type View =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ok"; data: OneClickData };

/** 수집·분석 진행 (12-08). step 0~2 = TEXT.steps, 3 = 결과 정리. pct = 막대 0~100 */
type Progress = { step: number; pct: number; note: string; failed: number };
// 막대 비율: 출처 수집이 가장 오래 걸려서 넓게 잡는다 (대략값)
const SPAN = { collect: [0, 60], analyze: [60, 85], law: [85, 97], read: [97, 100] } as const;

async function runAll(
  current: Run | null,
  onProgress: (p: Progress) => void = () => undefined,
): Promise<{ run: Run; data: OneClickData }> {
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
  // ② 선별 → 추출 → 고객사 판단 (서버 한 번)
  onProgress({ step: 1, pct: SPAN.analyze[0], note: "", failed: failedCount });
  await analyze(run.id);
  // ③ 법령 개정
  onProgress({ step: 2, pct: SPAN.law[0], note: "", failed: failedCount });
  const law = await fetchLaw(run.id);
  // 결과 읽기
  onProgress({ step: 3, pct: SPAN.read[0], note: "", failed: failedCount + law.errors.length });
  const failed = [
    ...collected
      .filter((c) => c.status === "failed")
      .map((c) => `${names.get(c.source) ?? c.source}(${c.message})`),
    ...law.errors.map((e) => `${TEXT.lawSource}(${e})`),
  ];
  return { run, data: await readResults(run, failed) };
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

// 화면을 다시 열었을 때: 이번 실행에 이미 결과가 있으면 그대로 보여 준다.
// 실패 출처 빨간 상자는 [고객사 선별하기]를 누른 그때만 띄운다(출처 배지에는 상태가 남는다).
async function loadSaved(run: Run): Promise<OneClickData | null> {
  const data = await readResults(run, []);
  return data.items.length > 0 || data.laws.length > 0 ? data : null;
}

function errorText(e: unknown): string {
  return e instanceof Error ? e.message : TEXT.unknownError;
}

const TOP_CUSTOMERS = 4; // 카드에 미리 보이는 고객사 수

function CustomerCard({ data, customers, onOpen }: { data: OneClickData | null; customers: CustomerSetting[]; onOpen: () => void }) {
  const counted = data ? countByCustomer(customers, buildLines(data).lines).filter((x) => x.rows.length > 0) : [];
  return (
    <BoardCard tag={TEXT.custTag} icon="👥" title={TEXT.custCard} style={{ minHeight: CARD_HEIGHT }}>
      {!data ? (
        <small style={{ color: color.muted }}>{TEXT.needRun}</small>
      ) : (
        <>
          <small style={{ color: color.muted }}>{TEXT.custDesc(counted.length)}</small>
          <InnerBox style={{ display: "grid", gap: 2 }}>
            {counted.length === 0 && <small style={{ color: color.muted }}>{TEXT.custNone}</small>}
            {counted.slice(0, TOP_CUSTOMERS).map(({ c, sure, maybe }) => (
              <small key={c.customer_id} style={{ color: sure > 0 ? color.success : color.warning, fontWeight: 700 }}>
                {TEXT.custLine(customerLabel(c), sure, maybe)}
              </small>
            ))}
            {counted.length > TOP_CUSTOMERS && <small style={{ color: color.muted }}>{TEXT.custMore(counted.length - TOP_CUSTOMERS)}</small>}
          </InnerBox>
        </>
      )}
      <button type="button" className="primary" disabled={!data} onClick={onOpen} style={{ marginTop: "auto" }}>
        {TEXT.open}
      </button>
    </BoardCard>
  );
}

function Chip({ text, n, fg }: { text: string; n: number | string; fg: string }) {
  return (
    <span style={{ padding: "2px 10px", borderRadius: 8, border: `1px solid ${fg}55`, background: `${fg}12`, color: fg, fontWeight: 700 }}>
      <small>
        {text} {n}
      </small>
    </span>
  );
}

function ReviewCard({ data, run, onOpen }: { data: OneClickData | null; run: Run | null; onOpen: () => void }) {
  const counts = data && run ? reviewCounts(data, run) : null;
  const left = counts ? counts.by.review_needed.length : 0;
  const lawsWait = counts ? counts.lawsWait : 0;
  // 법령(메일로) 메일로 가는 수/전체 (12-08): 기간 밖 [재안내 허용]도 메일로 가므로 허용 목록을 읽는다
  const [allowedIds, setAllowedIds] = useState<string[]>([]);
  useEffect(() => {
    if (!run) return;
    let alive = true;
    getReannounceAllowed(run.id)
      .then((r) => alive && setAllowedIds(r.allowed_ids))
      .catch(() => undefined); // 못 읽으면 기간 안 법령만 센다
    return () => {
      alive = false;
    };
  }, [run, data]);
  const laws = data && run ? lawCounts(data, run, allowedIds) : null;
  return (
    <BoardCard tag={TEXT.reviewTag} icon="📝" title={TEXT.reviewCard} style={{ minHeight: CARD_HEIGHT }}>
      {!counts ? (
        <small style={{ color: color.muted }}>{TEXT.needRun}</small>
      ) : (
        <>
          <small style={{ color: color.muted }}>{TEXT.reviewDesc}</small>
          <div style={{ display: "flex", flexWrap: "wrap", gap: space.xs }}>
            <Chip text={TEXT.count.relevant} n={counts.by.relevant.length} fg={color.success} />
            <Chip text={TEXT.count.review} n={left} fg={color.warning} />
            <Chip text={TEXT.count.irrelevant} n={counts.by.irrelevant.length} fg={color.muted} />
            <Chip text={TEXT.count.laws} n={laws ? `${laws.mail}/${laws.total}건` : counts.lawsIn} fg={color.info} />
          </div>
          <small style={{ fontWeight: 700, color: left + lawsWait > 0 ? color.warning : color.success }}>
            {left + lawsWait > 0 ? `△ ${TEXT.left(left, lawsWait)}` : TEXT.allDone}
          </small>
        </>
      )}
      <div style={{ display: "flex", gap: space.sm, alignItems: "center", flexWrap: "wrap", marginTop: "auto" }}>
        <button type="button" className="primary" disabled={!counts} onClick={onOpen} style={{ flex: 1, minWidth: 160 }}>
          {TEXT.open}
        </button>
        {counts && <GoDrafts left={left} laws={lawsWait} />}
      </div>
    </BoardCard>
  );
}

// 맨 위 넓은 상자: 두 칸을 가로로 다 쓰고, 높이는 고객사 카드의 1.5배.
/** 단계 줄 + 진행 막대 (12-08). 누르는 동안 끝난 단계는 ✔, 지금 단계는 ●, 남은 단계는 흐리게. */
function ProgressSteps({ progress, done }: { progress: Progress | null; done: boolean }) {
  const at = progress?.step ?? (done ? TEXT.steps.length : -1);
  return (
    <InnerBox style={{ display: "grid", gap: space.xs }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: space.sm, alignItems: "center" }}>
        {TEXT.steps.map((step, i) => {
          const fin = i < at;
          const now = i === at;
          return (
            <span key={step} style={{ display: "inline-flex", alignItems: "center", gap: space.xs }}>
              {i > 0 && <span style={{ color: fin || now ? color.primary : color.muted }}>→</span>}
              <span
                style={{
                  padding: "1px 8px",
                  borderRadius: 6,
                  background: now ? color.primarySoft : color.surface,
                  border: `1px solid ${now ? color.primary : color.border}`,
                  color: fin ? color.success : now ? color.primary : progress ? color.muted : color.text,
                  fontWeight: now ? 700 : 400,
                }}
              >
                <small>{fin ? `✔ ${step}` : now ? `● ${step}` : step}</small>
              </span>
            </span>
          );
        })}
      </div>
      {progress && (
        <>
          <div
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(progress.pct)}
            style={{ height: 8, borderRadius: 4, background: color.border, overflow: "hidden" }}
          >
            <div style={{ width: `${progress.pct}%`, height: "100%", background: color.primary, transition: "width .4s ease" }} />
          </div>
          <small style={{ color: color.muted }}>
            {Math.round(progress.pct)}% · {TEXT.stepNow[progress.step]}
            {progress.note}
            {progress.failed > 0 && <span style={{ color: color.warning }}> · {TEXT.failedSoFar(progress.failed)}</span>}
          </small>
        </>
      )}
    </InnerBox>
  );
}

function SelectBox({ run, view, onRun, progress }: { run: Run | null; view: View; onRun: () => void; progress: Progress | null }) {
  const done = view.kind === "ok";
  // 표기는 월~금(서버 shown_*), 실제 수집은 토~금 (12/7 KHW 금요일 마감, core/period.py)
  const footer = [
    run ? `${run.week_label} (${run.shown_start} ~ ${run.shown_end} · 수집 ${run.period_start} ~ ${run.period_end})` : TEXT.notRun,
    done ? TEXT.aiNote : "",
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <BoardCard
      tag={TEXT.selectTag}
      icon="🔎"
      title={TEXT.selectTitle}
      help={<HelpTip lines={TEXT.selectHelp} />}
      footer={footer}
      style={{ gridColumn: "1 / -1", minHeight: CARD_HEIGHT * 1.5 }}
    >
      <p style={{ margin: 0, color: color.muted }}>{TEXT.selectDesc}</p>
      <ProgressSteps progress={progress} done={done} />
      {view.kind === "ok" && view.data.sources.length > 0 && <SourceStatus rows={view.data.sources} compact />}
      {/* 수집·분석 중에는 진행 막대가 대신한다. 저장된 결과를 읽을 때만 기본 로딩 */}
      {view.kind === "loading" && !progress && <Loading />}
      {view.kind === "error" && <ErrorState message={view.message} onRetry={onRun} />}
      {view.kind === "ok" && view.data.failed.length > 0 && (
        <ErrorState message={`${TEXT.failedSources}: ${view.data.failed.join(", ")}`} />
      )}
      {run?.closed_at && <small style={{ color: color.muted }}>{TEXT.closed}</small>}
      <button
        type="button"
        className="primary"
        disabled={view.kind === "loading" || !!run?.closed_at}
        onClick={onRun}
        style={{ width: "100%", marginTop: "auto" }}
      >
        {done ? TEXT.rerun : TEXT.runAll}
      </button>
    </BoardCard>
  );
}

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
  const [popup, setPopup] = useState<"customers" | "review" | null>(null);
  const [judgeErr, setJudgeErr] = useState(""); // 고객사 목록을 못 읽어 다시 판단을 멈춤 (12-09)
  const closePopup = useCallback(() => setPopup(null), []);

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
    })().catch((e: unknown) => {
      if (alive) setView({ kind: "error", message: errorText(e) });
    });
    return () => {
      alive = false;
    };
  }, [loadSummaries, pickedId, noRun]);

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
      void loadSummaries(res.run.id);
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
  const lines = view.kind === "ok" ? buildLines(view.data).lines : [];
  const board = run && view.kind === "ok" && (
    <ReviewBoard data={view.data} run={run} onChanged={refreshBoard} summaries={summaries} summarizing={summarizing} bare />
  );

  const locked = !!run?.closed_at; // 마감한 주차: 고치는 버튼 잠금 (12-10, _components/locked.ts)
  return (
    <LockedContext.Provider value={locked}>
      <div style={{ display: "flex", alignItems: "center", gap: space.md, flexWrap: "wrap", margin: `0 0 ${space.md}px` }}>
        <h1 style={{ margin: 0, fontSize: 22, flex: 1 }}>{TEXT.title}</h1>
        {/* 사이드바 "고객사 키워드 등록" 메뉴(KHS 요청)가 생기기 전까지 쓰는 버튼 */}
        <Link href={`/collect/?${CUSTOMER_PARAM}=1`} scroll={false} className="button-link">
          {TEXT.customerKeywords}
        </Link>
      </div>
      {judgeErr && (
        <p role="alert" style={{ color: color.danger, border: `1px solid ${color.danger}`, borderRadius: 8, padding: space.sm, margin: `0 0 ${space.md}px`, fontWeight: 700 }}>
          ✖ {judgeErr}
        </p>
      )}
      <Suspense fallback={null}>
        <CustomerPopupGate onChanged={() => void customersChanged()} />
      </Suspense>
      <div style={GRID}>
        <SelectBox run={run} view={view} onRun={onRun} progress={progress} />
        <CustomerCard data={data} customers={customers} onOpen={() => setPopup("customers")} />
        <ReviewCard data={data} run={run} onOpen={() => setPopup("review")} />
      </div>

      {popup === "customers" && (
        <Modal title={TEXT.custTitle} onClose={closePopup}>
          <CustomerSummary customers={customers} lines={lines} ready={ready} bare />
        </Modal>
      )}
      {popup === "review" && board && (
        <Modal title={TEXT.reviewTitle} onClose={closePopup}>
          {locked && <p style={{ margin: `0 0 ${space.sm}px`, color: color.muted, fontWeight: 700 }}>{TEXT.closed}</p>}
          {board}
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
