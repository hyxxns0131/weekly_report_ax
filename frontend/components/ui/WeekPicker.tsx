"use client";
// 맨 위 줄 보고 주차 고르기 (C-06, 12/7 KHW). 고르면 모든 화면이 그 주차로 바뀐다(RunStatusContext).
// 기간은 서버가 준 표기 기간(shown_start~shown_end, 월~마감일)을 그대로 쓴다. 수집은 지난 마감 다음 날~마감일 (core/period.py).
// 브라우저 기본 <select>는 홈의 흰 글자를 목록까지 물려받아 흰 바탕에 흰 글자로 안 보여서, 직접 그린 목록을 쓴다.
// 12/7: 주차가 쌓여도 목록이 길어지지 않게 연도(◀ ▶) → 월(1~12월) → 그 달 주차 순서로 고른다.
// 주차가 속한 달은 주차 이름의 달(발송 월요일 기준)이다. 예: 11/30~12/4는 "12월 1주차"라 12월에 있다.
import { useEffect, useRef, useState } from "react";
import type { Run } from "../../lib/types/core";
import { useRunStatus } from "./RunStatusContext";
import { color } from "./tokens";

const TEXT = {
  label: "보고 주차",
  pick: "보고 주차 고르기",
  latest: "최신",
  closed: "마감됨",
  open: "마감 전",
  prevYear: "이전 연도",
  nextYear: "다음 연도",
  year: (y: number) => `${y}년`,
  month: (m: number) => `${m}월`,
  count: (y: number, m: number, n: number) => `${y}년 ${m}월 · ${n}주`,
  toLatest: "최신 주차로",
};

const DAYS = ["일", "월", "화", "수", "목", "금", "토"];
const MONTHS = Array.from({ length: 12 }, (_, i) => i + 1);

function day(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${m}/${d}(${DAYS[new Date(y, m - 1, d).getDay()]})`;
}

/** "2026년 12월 1주차" → "12월 1주차" */
function short(run: Run): string {
  return run.week_label.replace(/^\d{4}년 /, "");
}

/** 주차가 속한 연도·월: 주차 이름에서 읽는다. 이름 모양이 다르면 표기 끝(금요일)의 연·월 */
function yearMonth(run: Run): { y: number; m: number } {
  const hit = /^(\d{4})년\s*(\d{1,2})월/.exec(run.week_label);
  if (hit) return { y: Number(hit[1]), m: Number(hit[2]) };
  const [y, m] = run.shown_end.split("-").map(Number);
  return { y, m };
}

function Tag({ text, tone }: { text: string; tone: "primary" | "muted" | "success" }) {
  const fg = tone === "primary" ? color.primary : tone === "success" ? color.success : color.muted;
  return (
    <span style={{ fontSize: 12, fontWeight: 700, color: fg, background: tone === "primary" ? color.primarySoft : color.frame, padding: "2px 8px", borderRadius: 999 }}>
      {text}
    </span>
  );
}

const arrowStyle = (disabled: boolean) =>
  ({
    all: "unset",
    width: 30,
    height: 30,
    textAlign: "center",
    borderRadius: 8,
    background: color.frame,
    cursor: disabled ? "default" : "pointer",
    opacity: disabled ? 0.3 : 1,
  }) as const;

export function WeekPicker({ run }: { run: Run }) {
  const { runs, select } = useRunStatus();
  const [open, setOpen] = useState(false);
  const [view, setView] = useState(() => yearMonth(run));
  const box = useRef<HTMLDivElement>(null);

  // 열 때마다 지금 보고 있는 주차의 연도·월을 펼친다
  useEffect(() => {
    if (open) setView(yearMonth(run));
  }, [open, run]);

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

  const placed = runs.map((r) => ({ r, ...yearMonth(r) }));
  const years = [...new Set(placed.map((p) => p.y))].sort((a, b) => a - b);
  const monthsWith = new Set(placed.filter((p) => p.y === view.y).map((p) => p.m));
  const shown = placed.filter((p) => p.y === view.y && p.m === view.m);

  /** 연도를 넘기면 그해의 가장 늦은 달을 펼친다 */
  function goYear(y: number) {
    const ms = placed.filter((p) => p.y === y).map((p) => p.m);
    if (ms.length) setView({ y, m: Math.max(...ms) });
  }

  const prevYear = years.filter((y) => y < view.y).pop();
  const nextYear = years.find((y) => y > view.y);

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
          · {day(run.shown_start)} ~ {day(run.shown_end)}
        </span>
        <span aria-hidden style={{ fontSize: 11, marginLeft: 2, transform: open ? "rotate(180deg)" : "none", transition: "transform .15s" }}>
          ▼
        </span>
      </button>
      {open && (
        <div
          style={{
            position: "absolute",
            top: "calc(100% + 14px)",
            left: -18,
            zIndex: 50,
            width: 300,
            maxWidth: "calc(100vw - 32px)",
            padding: 12,
            background: color.surface,
            color: color.text,
            borderRadius: 16,
            boxShadow: "0 10px 30px rgba(30, 70, 140, 0.18)",
            fontWeight: 500,
            boxSizing: "border-box",
          }}
        >
          {/* 연도 넘기기 */}
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 }}>
            <button
              type="button"
              aria-label={TEXT.prevYear}
              disabled={prevYear === undefined}
              onClick={() => prevYear !== undefined && goYear(prevYear)}
              style={arrowStyle(prevYear === undefined)}
            >
              ◀
            </button>
            <strong>{TEXT.year(view.y)}</strong>
            <button
              type="button"
              aria-label={TEXT.nextYear}
              disabled={nextYear === undefined}
              onClick={() => nextYear !== undefined && goYear(nextYear)}
              style={arrowStyle(nextYear === undefined)}
            >
              ▶
            </button>
          </div>

          {/* 월 고르기: 주차가 있는 달만 누를 수 있다 */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: 4, marginBottom: 10 }}>
            {MONTHS.map((m) => {
              const has = monthsWith.has(m);
              const on = has && m === view.m;
              return (
                <button
                  key={m}
                  type="button"
                  disabled={!has}
                  aria-pressed={on}
                  onClick={() => setView({ y: view.y, m })}
                  style={{
                    all: "unset",
                    textAlign: "center",
                    padding: "6px 0",
                    borderRadius: 8,
                    fontSize: 13,
                    fontWeight: has ? 700 : 400,
                    cursor: has ? "pointer" : "default",
                    color: on ? "#fff" : has ? color.text : color.muted,
                    opacity: has ? 1 : 0.4,
                    background: on ? color.primary : "transparent",
                  }}
                >
                  {TEXT.month(m)}
                </button>
              );
            })}
          </div>

          {/* 그 달 주차 */}
          <ul role="listbox" aria-label={TEXT.pick} style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {shown.map(({ r }) => {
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
                        {r.id === runs[0]?.id && <Tag text={TEXT.latest} tone="primary" />}
                        <Tag text={r.closed_at ? TEXT.closed : TEXT.open} tone={r.closed_at ? "success" : "muted"} />
                      </span>
                      <span style={{ fontSize: 13, color: color.muted }}>
                        {day(r.shown_start)} ~ {day(r.shown_end)}
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              borderTop: `1px solid ${color.frame}`,
              marginTop: 8,
              paddingTop: 8,
              fontSize: 13,
            }}
          >
            <span style={{ color: color.muted }}>{TEXT.count(view.y, view.m, shown.length)}</span>
            <button
              type="button"
              onClick={() => pick(runs[0]?.id ?? run.id)}
              style={{ all: "unset", cursor: "pointer", color: color.primary, fontWeight: 700 }}
            >
              {TEXT.toLatest}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
