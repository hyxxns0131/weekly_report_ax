"use client";
// 주차(실행)가 있어야 쓰는 화면의 공통 틀 (KHS). 불러오는 중·오류·실행 없음을 처리한다.
// 12/7: 맨 위 줄 드롭다운에서 고른 주차를 쓰고, 지난 주차면 띠(WeekBanner)를 띄운다.
import Link from "next/link";
import { Fragment, type ReactNode } from "react";
import type { Run } from "../../lib/types/core";
import { useCurrentRun } from "../../lib/hooks/useCurrentRun";
import { shownEnd } from "../../lib/period";
import { EmptyState } from "./EmptyState";
import { ErrorState } from "./ErrorState";
import { Loading } from "./Loading";
import { WeekBanner } from "./WeekBanner";
import { color } from "./tokens";

export function RunGate({
  title,
  aside,
  children,
}: {
  title: string;
  /** 실행이 없어도 제목 아래에 늘 보이는 부분 (예: AI 연결 상태) */
  aside?: ReactNode;
  children: (run: Run) => ReactNode;
}) {
  const state = useCurrentRun();
  return (
    <>
      <div style={{ display: "flex", alignItems: "baseline", gap: 12, marginBottom: 16 }}>
        <h1 style={{ margin: 0, fontSize: 22 }}>{title}</h1>
        {state.kind === "ok" && (
          <span style={{ color: color.muted }}>
            {state.run.week_label} ({state.run.period_start} ~ {shownEnd(state.run.period_start)})
          </span>
        )}
      </div>
      <WeekBanner />
      {aside}
      {state.kind === "loading" && <Loading />}
      {state.kind === "error" && <ErrorState message={state.message} />}
      {state.kind === "none" && (
        <EmptyState
          message="이번 주 실행이 없습니다. 이번 주 현황에서 [주간 실행 만들기]를 먼저 눌러 주세요."
          action={<Link href="/">이번 주 현황으로</Link>}
        />
      )}
      {state.kind === "ok" && <Fragment key={state.run.id}>{children(state.run)}</Fragment>}
    </>
  );
}
