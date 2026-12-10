"use client";
// 진행 단계 표시: 단계 이름과 상태만 (수집 내용은 보여 주지 않는다).

import { Badge } from "../../../components/ui/Badge";
import type { Tone } from "../../../components/ui/tokens";
import type { AutoStep, AutoStepState } from "../../../lib/types/core";

const MARK: Record<AutoStepState, { tone: Tone; mark: string }> = {
  wait: { tone: "muted", mark: "○" },
  running: { tone: "info", mark: "⏳" },
  done: { tone: "success", mark: "✓" },
  skipped: { tone: "muted", mark: "–" },
  failed: { tone: "danger", mark: "✕" },
};

export function StepPills({ steps }: { steps: AutoStep[] }) {
  return (
    <ul style={{ listStyle: "none", padding: 0, margin: "14px 0 0", display: "grid", gap: 6 }}>
      {steps.map((s) => (
        <li key={s.id} style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13 }}>
          <Badge tone={MARK[s.state].tone}>
            {MARK[s.state].mark} {s.name}
          </Badge>
          {s.message && <span>{s.message}</span>}
        </li>
      ))}
    </ul>
  );
}
