"use client";
// 맨 위 줄 보고 주차 고르기 (C-06, 12/7 KHW). 고르면 모든 화면이 그 주차로 바뀐다(RunStatusContext).
// 기간은 메일 부적합일자처럼 월~금으로 보여 준다(lib/period.ts, 수집은 월~일 그대로).
// 브라우저 기본 <select>는 홈의 흰 글자를 목록까지 물려받아 흰 바탕에 흰 글자로 안 보여서, 직접 그린 목록을 쓴다.
import { useEffect, useRef, useState } from "react";
import { shownEnd } from "../../lib/period";
import type { Run } from "../../lib/types/core";
import { useRunStatus } from "./RunStatusContext";
import { color } from "./tokens";

const TEXT = {
  label: "보고 주차",
  pick: "보고 주차 고르기",
  latest: "최신",
  closed: "마감됨",
  open: "마감 전",
};

const DAYS = ["일", "월", "화", "수", "목", "금", "토"];

function day(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${m}/${d}(${DAYS[new Date(y, m - 1, d).getDay()]})`;
}

/** "2026년 12월 1주차" → "12월 1주차" */
function short(run: Run): string {
  return run.week_label.replace(/^\d{4}년 /, "");
}

function Tag({ text, tone }: { text: string; tone: "primary" | "muted" | "success" }) {
  const fg = tone === "primary" ? color.primary : tone === "success" ? color.success : color.muted;
  return (
    <span style={{ fontSize: 12, fontWeight: 700, color: fg, background: tone === "primary" ? color.primarySoft : color.frame, padding: "2px 8px", borderRadius: 999 }}>
      {text}
    </span>
  );
}

export function WeekPicker({ run }: { run: Run }) {
  const { runs, select } = useRunStatus();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  // 바깥을 누르거나 Esc를 누르면 닫는다
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function pick(id: number) {
    setOpen(false);
    if (id !== run.id) select(id === runs[0]?.id ? null : id);
  }

  return (
    <div ref={box} style={{ position: "relative" }}>
      <button
        type="button"
        aria-label={TEXT.pick}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        style={{ all: "unset", cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 6 }}
      >
        <span className="top-muted">{TEXT.label}</span>
        <span>{short(run)}</span>
        <span className="top-muted">
          · {day(run.period_start)} ~ {day(shownEnd(run.period_start))}
        </span>
        <span aria-hidden style={{ fontSize: 11, marginLeft: 2, transform: open ? "rotate(180deg)" : "none", transition: "transform .15s" }}>
          ▼
        </span>
      </button>
      {open && (
        <ul
          role="listbox"
          aria-label={TEXT.pick}
          style={{
            position: "absolute",
            top: "calc(100% + 14px)",
            left: -18,
            zIndex: 50,
            width: 260,
            maxWidth: "calc(100vw - 32px)",
            maxHeight: 360,
            overflowY: "auto",
            margin: 0,
            padding: 8,
            listStyle: "none",
            background: color.surface,
            color: color.text,
            borderRadius: 16,
            boxShadow: "0 10px 30px rgba(30, 70, 140, 0.18)",
            fontWeight: 500,
          }}
        >
          {runs.map((r, i) => {
            const selected = r.id === run.id;
            return (
              <li key={r.id} role="option" aria-selected={selected}>
                <button
                  type="button"
                  onClick={() => pick(r.id)}
                  style={{
                    all: "unset",
                    boxSizing: "border-box",
                    width: "100%",
                    cursor: "pointer",
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    padding: "10px 12px",
                    borderRadius: 10,
                    background: selected ? color.primarySoft : "transparent",
                  }}
                  onMouseEnter={(e) => {
                    if (!selected) e.currentTarget.style.background = color.frame;
                  }}
                  onMouseLeave={(e) => {
                    if (!selected) e.currentTarget.style.background = "transparent";
                  }}
                >
                  <span style={{ width: 14, color: color.primary, fontWeight: 800 }}>{selected ? "✓" : ""}</span>
                  <span style={{ display: "grid", gap: 4, flex: 1 }}>
                    {/* 표시는 주차 이름 옆에: 좁은 창에서도 오른쪽이 잘리지 않게 */}
                    <span style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                      <span style={{ fontWeight: 700, color: selected ? color.primary : color.text }}>{short(r)}</span>
                      {i === 0 && <Tag text={TEXT.latest} tone="primary" />}
                      <Tag text={r.closed_at ? TEXT.closed : TEXT.open} tone={r.closed_at ? "success" : "muted"} />
                    </span>
                    <span style={{ fontSize: 13, color: color.muted }}>
                      {day(r.period_start)} ~ {day(shownEnd(r.period_start))}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
