"use client";
// B2-01 보고서 미리보기 (KHW).
// - 발송할 본문(report.text)과 메일에 넣기 전 확인할 것(report.check)을 나눠 보여 준다.
//   check는 화면 전용이라 메일 초안에 들어가지 않는다. 확인·확정은 b1 화면에서 한다.
// - [본문 복사]는 본문(report.text)만 복사한다.
// - 법령 재안내 글은 오늘의 팁처럼 보고서 위 칸(ReannouncePanel)에서 쓴다.
import { useState, type ReactNode } from "react";
import { AiBadge, Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import type { ReportOut } from "../../../lib/types/b2";
import type { Run } from "../../../lib/types/core";

const TEXT = {
  title: "주간 보고서",
  bodyLabel: "발송할 본문",
  checkLabel: "⚠ 메일에 넣기 전 확인할 것 · 메일에 들어가지 않음",
  checkHelp:
    "이 목록은 메일 초안에 들어가지 않아요. 자료 선별·고객사 판단·법령 정리 화면에서 확인한 뒤 [보고서 조립]을 다시 눌러 주세요.",
  // 주황 상자의 "■ 묶음 이름 (N건)" 줄을 세어 무엇을 몇 건 봐야 하는지 한 줄로 알려 준다.
  // 건수가 없는 안내 줄(재안내·오늘의 팁 안내 등)은 "안내 N개"로 함께 센다.
  checkWarn: (total: number, parts: string[], hints: number) => {
    const hintText = hints > 0 ? `안내 ${hints}개` : "";
    if (total > 0) {
      const all = [...parts, hintText].filter(Boolean).join(" · ");
      return `⚠ 메일에 넣기 전 확인할 것 ${total}건 · ${all} (아래 주황 상자)`;
    }
    return hints > 0
      ? `⚠ 확인할 ${hintText}가 있어요. 아래 주황 상자를 봐 주세요.`
      : "⚠ 확인할 안내가 있어요. 아래 주황 상자를 봐 주세요.";
  },
  noCheck: "정리할 것이 없습니다.",
  copy: "본문 복사",
  copied: "본문을 복사했어요.",
  copyFailed: "복사하지 못했어요. 본문을 직접 선택해 복사해 주세요.",
  counts: (s1: number, s2: number, review: number) =>
    `부적합·검사지시 ${s1}건 · 법령 개정 ${s2}건 · 검토 필요 ${review}건`,
};

function mmdd(iso: string): string {
  return `${iso.slice(5, 7)}/${iso.slice(8, 10)}`;
}

const preStyle = { whiteSpace: "pre-wrap", fontSize: 13, margin: 0 } as const;

// [글자](주소) 링크 (12/12 KHW: 부적합 원문 주소에 찾을 글자가 붙어 아주 길어져 미리보기를 덮었음)
const MD_LINK = /\[([^\]\n]+)\]\((https?:\/\/[^)\s]+)\)/g;

/** 미리보기에서는 링크 주소를 숨기고 글자에만 링크를 건다. 복사·메일은 원래 글 그대로. */
function withLinks(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(MD_LINK)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    out.push(
      <a key={at} href={m[2]} target="_blank" rel="noreferrer">
        {m[1]}
      </a>,
    );
    last = at + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/**
 * 확인 목록의 "■ …" 줄을 센다.
 * - "■ 묶음 이름 (N건)" 줄: 건수를 더하고, 이름은 " · " 앞·끝 괄호 설명을 빼고 짧게.
 * - 건수가 없는 "■ …" 줄(안내): hints로 센다.
 * (나중에 백엔드가 묶음별 건수를 따로 내려 주면 글자를 읽지 않아도 된다 — PR 리뷰 후속)
 */
function countChecks(check: string): { total: number; parts: string[]; hints: number } {
  const parts: string[] = [];
  let total = 0;
  let hints = 0;
  for (const m of check.matchAll(/^\s*■ (.+?)\s*$/gm)) {
    const counted = /^(.+?) \((\d+)건\)$/.exec(m[1]);
    if (!counted) {
      hints += 1;
      continue;
    }
    const n = Number(counted[2]);
    if (n === 0) continue;
    total += n;
    const name = counted[1].split(" · ")[0].replace(/\s*\([^)]*\)$/, ""); // 끝의 괄호 설명은 뺀다
    parts.push(`${name} ${n}`);
  }
  return { total, parts, hints };
}

export function ReportPreview({ report, run }: { report: ReportOut; run: Run }) {
  const [note, setNote] = useState<string | null>(null);

  const r = report.report;
  const body = report.text;
  const check = report.check ?? "";
  const checks = countChecks(check);

  async function copyBody() {
    try {
      await navigator.clipboard.writeText(body);
      setNote(TEXT.copied);
    } catch {
      // 클립보드 권한이 없는 화면(내장 브라우저 등)에서는 숨긴 입력칸을 골라 복사한다.
      const area = document.createElement("textarea");
      area.value = body;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(area);
      setNote(ok ? TEXT.copied : TEXT.copyFailed);
    }
  }

  return (
    <section style={{ background: color.card, borderRadius: 20, padding: 20, marginBottom: 16 }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
        <strong style={{ fontSize: 16 }}>
          {TEXT.title} · {r.week_label} ({mmdd(run.shown_start)}~{mmdd(run.shown_end)})
        </strong>
        <AiBadge />
        <button type="button" onClick={copyBody} style={{ marginLeft: "auto" }}>
          {TEXT.copy}
        </button>
      </div>
      <p style={{ margin: "6px 0 12px", color: color.muted, fontSize: 14 }}>
        {TEXT.counts(r.section1_items.length, r.section2_items.length, report.review_needed)}
      </p>
      {check && <p style={{ margin: "0 0 12px", color: color.warning, fontWeight: 700, fontSize: 14 }}>{TEXT.checkWarn(checks.total, checks.parts, checks.hints)}</p>}
      {note && <p role="status" style={{ margin: "0 0 12px", fontSize: 14 }}>{note}</p>}

      <div aria-label={TEXT.bodyLabel} style={{ background: color.surface, borderRadius: 14, padding: 16 }}>
        <div style={{ marginBottom: 8 }}>
          <Badge tone="muted">{TEXT.bodyLabel}</Badge>
        </div>
        <pre style={preStyle}>{withLinks(body)}</pre>
      </div>

      <div
        aria-label={TEXT.checkLabel}
        style={{
          marginTop: 12,
          background: color.surface,
          border: `2px solid ${color.warning}`,
          borderRadius: 14,
          padding: 16,
        }}
      >
        <div style={{ marginBottom: 6 }}>
          <Badge tone="warning">{TEXT.checkLabel}</Badge>
        </div>
        <p style={{ margin: "0 0 8px", color: color.muted, fontSize: 13 }}>{TEXT.checkHelp}</p>
        <pre style={preStyle}>{check ? withLinks(check) : TEXT.noCheck}</pre>
      </div>
    </section>
  );
}
