"use client";
// [AI가 고른 재안내] (KHS, 12/11 HS). 담당자가 고르지 않는다. 읽기만.
// 후보: b1 재안내 후보(예전에 안내한 법령, 시행일이 마감일 기준 6개월 전 ~ 6개월 뒤, 시행일 없으면 뺌).
// 고객사마다 AI가 고객사 키워드를 보고 넣을 법령을 고른다(b1이 정한 받는 고객사 안에서).
// 담당자용 요약에는 한 고객사라도 받는 법령이 모두 들어간다.

import { useEffect, useState } from "react";
import { Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import { getAutoReannounce, redoAutoReannounce } from "../../../lib/api/core";
import type { ReannounceView, ReannounceWhen } from "../../../lib/types/core";

const TEXT = {
  title: "AI가 고른 재안내",
  lead: "예전에 안내한 법령 중 시행일이 마감일 기준 6개월 전 ~ 6개월 뒤인 것을 고객사마다 AI가 키워드로 중요도를 보고 넣어요. 담당자용 요약에는 고객사들이 받는 법령이 모두 들어가요. 이번 주 새 개정이 없으면 재안내는 꼭 넣어요.",
  newLaw: "이번 주 새 법령 개정이 있어 재안내는 메일에 넣지 않아요.",
  empty: "다시 안내할 법령 후보가 없어요.",
  staffText: "보고서·메일 탭에서 담당자가 쓴 재안내 글을 쓰고 있어요. AI 결과로 바꾸려면 [AI가 다시 고르기]를 눌러 주세요.",
  redo: "AI가 다시 고르기",
  redoing: "고객사별로 고르는 중…",
  redone: "AI가 다시 골랐어요. 메일에 넣으려면 위의 [메일 다시 만들기]를 눌러 주세요.",
  who: (ids: string[], included: boolean) =>
    !included ? "이번 주 안 넣음" : ids.length ? `받는 고객사 ${ids.join(", ")}` : "담당자용 요약에만",
  last: (w: string) => `마지막 안내 ${w || "확인 필요"}`,
  eff: (d: string | null) => (d ? `시행 ${d}` : "시행일 확인 필요"),
};

const GROUPS: ReannounceWhen[] = ["곧 시행", "이미 시행"];
const TONE = { "곧 시행": "info", "이미 시행": "muted" } as const;

export function ReannouncePanel({
  runId,
  reload,
  locked,
  onChanged,
}: {
  runId: number;
  reload: number;
  locked: boolean;
  onChanged?: () => void; // 다시 고른 뒤 위의 [메일 다시 만들기] 안내(freshness)를 다시 읽게
}) {
  const [data, setData] = useState<ReannounceView | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    getAutoReannounce(runId)
      .then(setData)
      .catch((e: unknown) => setNote(e instanceof Error ? e.message : String(e)));
  }, [runId, reload]);

  if (!data) return note ? <p style={{ color: color.danger, fontSize: 13 }}>{note}</p> : null;

  const redo = async () => {
    setBusy(true);
    setNote(null);
    try {
      setData(await redoAutoReannounce(runId));
      setNote(TEXT.redone);
      onChanged?.();
    } catch (e: unknown) {
      setNote(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const off = busy || locked;
  return (
    <div style={{ marginTop: 16 }}>
      <div style={{ fontWeight: 700, fontSize: 15 }}>{TEXT.title}</div>
      <div style={{ color: color.muted, fontSize: 12, margin: "2px 0 8px" }}>{TEXT.lead}</div>
      {data.has_new_law && <div style={{ fontSize: 13, color: color.warning }}>{TEXT.newLaw}</div>}
      {data.items.length === 0 && <div style={{ fontSize: 13 }}>{TEXT.empty}</div>}
      {GROUPS.map((g) => {
        const rows = data.items.filter((i) => i.when === g);
        if (rows.length === 0) return null;
        return (
          <div key={g} style={{ marginBottom: 8 }}>
            <Badge tone={TONE[g]}>{g}</Badge>
            <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
              {rows.map((i) => (
                <li key={i.law_id} style={{ fontSize: 13, padding: "3px 0", opacity: i.included ? 1 : 0.6 }}>
                  {i.included ? "✔ " : ""}
                  {i.title}
                  <span style={{ color: color.muted, fontSize: 12 }}>
                    {" "}
                    · {TEXT.eff(i.effective_at)} · {TEXT.last(i.last_announced)} ·{" "}
                    <b style={{ color: i.included ? color.primary : color.muted }}>{TEXT.who(i.customers, i.included)}</b>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
      {data.staff_text && (
        <div style={{ fontSize: 12, color: color.warning, margin: "6px 0" }}>
          {TEXT.staffText}{" "}
          <button
            type="button"
            onClick={redo}
            disabled={off}
            style={{
              marginLeft: 6,
              background: off ? color.muted : color.primary,
              color: "#fff",
              border: "none",
              borderRadius: 8,
              padding: "6px 12px",
              fontSize: 12,
              fontWeight: 700,
              cursor: off ? "not-allowed" : "pointer",
            }}
          >
            {busy ? TEXT.redoing : TEXT.redo}
          </button>
        </div>
      )}
      {note && <div style={{ fontSize: 13, marginTop: 6 }}>{note}</div>}
    </div>
  );
}
