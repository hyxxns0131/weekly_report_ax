"use client";
// 이번 주 현황 (C-06, KHS). DESIGN.md 3장: 진행 칸 2개 + 사람이 확인할 일.
// 11/28 디자인: 위쪽 파란 그라데이션 띠(layout.tsx .home) 위에 흰 카드. 내용·버튼은 그대로.
// 버튼은 [주간 실행 만들기](실행이 없을 때만)와 [이어서 하기]·[결과 보기]뿐이다.
// 12/6: 맨 위에 "이번 주 한눈에" 숫자 칸, 할 일에는 메일 이름표(고객사 표시 이름은 b1 설정 API에서).
// 12/10 홈 UI(LSY 임시): 오늘 할 일 카드(마감일 한 줄) → 왼쪽 자료 선별 숫자, 오른쪽 이번 주 알림. 진행 칸·할 일 목록은 뺌.
// 12/7: 주차 마감 카드. 마감하는 날(그 주 마지막 평일)이 되면 위로 올리고, 평소에는 맨 아래에 둔다.

import { useEffect, useState } from "react";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorState } from "../components/ui/ErrorState";
import { Loading } from "../components/ui/Loading";
import { useRunStatus } from "../components/ui/RunStatusContext";
import { WeekBanner } from "../components/ui/WeekBanner";
import { getCustomers } from "../lib/api/b1/settings";
import { createRun } from "../lib/api/core";
import { CloseWeekCard } from "./_components/CloseWeekCard";
import { NewsCard } from "./_components/NewsCard";
import { isMailTime, TodayCard } from "./_components/TodayCard";
import { WeekSummary } from "./_components/WeekSummary";

const TEXT = {
  empty: "이번 주 실행이 없습니다.",
  create: "주간 실행 만들기",
  createFailed: "주간 실행을 만들지 못했습니다",
};

export default function HomePage() {
  const { state, reload } = useRunStatus();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // 고객사 표시 이름 (가명 ID → 이름). 못 받으면 가명 ID 그대로 보여 준다.
  const [names, setNames] = useState<Record<string, string>>({});
  useEffect(() => {
    getCustomers()
      .then((rows) => setNames(Object.fromEntries(rows.map((r) => [r.customer_id, r.display_name]))))
      .catch(() => setNames({}));
  }, []);

  async function onCreate() {
    setBusy(true);
    setError(null);
    try {
      await createRun();
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : TEXT.createFailed);
    } finally {
      setBusy(false);
    }
  }

  // 마감 전인데 마감하는 날(그 주 마지막 평일)이 됐으면 마감 카드를 맨 위로 (마감을 잊지 않게)
  const closeOnTop = state.kind === "ok" && !state.status.run.closed_at && isMailTime(state.status);

  return (
    <>
      {error && <ErrorState message={error} />}
      {state.kind === "loading" && <Loading />}
      {state.kind === "error" && <ErrorState message={state.message} onRetry={reload} />}
      {state.kind === "none" && (
        <div className="white-card">
          <EmptyState
          message={TEXT.empty}
          action={
            <button type="button" className="primary" onClick={onCreate} disabled={busy}>
              {TEXT.create}
            </button>
          }
          />
        </div>
      )}
      {state.kind === "ok" && (
        <>
          <WeekBanner />
          <TodayCard status={state.status} onChanged={reload} />
          {closeOnTop && <CloseWeekCard run={state.status.run} names={names} />}
          <div style={{ flex: 1, display: "flex", gap: 16, flexWrap: "wrap", alignItems: "stretch" }}>
            <WeekSummary counts={state.status.counts} run={state.status.run} />
            <NewsCard runId={state.status.run.id} />
          </div>
          {/* 12/10 홈 UI: 마감 칸은 메일 발송 준비 때(위)와 마감한 뒤(아래)에만. 오전 수집 때는 한 화면에 들어가게 숨긴다 */}
          {!closeOnTop && state.status.run.closed_at && <CloseWeekCard run={state.status.run} names={names} />}
        </>
      )}
    </>
  );
}
