"use client";
// 지난 주차를 보고 있을 때 화면 위에 띄우는 띠 (C-06, 12/7 KHW).
// 맨 위 줄 드롭다운에서 지난 주차를 골랐다는 것을 잊지 않게, 각 화면 제목 아래에 한 줄로 보여 준다.
import { useRunStatus } from "./RunStatusContext";
import { color } from "./tokens";

const TEXT = {
  past: (label: string) => `지난 주차(${label})를 보고 있어요.`,
  closed: (by: string, at: string) => ` 마감됨 · ${by} ${at.slice(5, 10).replace("-", "/")}`,
  toLatest: "최신 주차로",
};

export function WeekBanner() {
  const { state, isLatest, select } = useRunStatus();
  if (state.kind !== "ok" || isLatest) return null;
  const run = state.status.run;
  return (
    <div
      role="status"
      style={{
        display: "flex",
        alignItems: "center",
        gap: 12,
        flexWrap: "wrap",
        marginBottom: 16,
        padding: "10px 16px",
        borderRadius: 12,
        background: color.frame,
        color: color.text,
      }}
    >
      <span>
        {TEXT.past(run.week_label)}
        {run.closed_at && <span style={{ color: color.muted }}>{TEXT.closed(run.closed_by ?? "", run.closed_at)}</span>}
      </span>
      <button type="button" onClick={() => select(null)} style={{ marginLeft: "auto" }}>
        {TEXT.toLatest}
      </button>
    </div>
  );
}
