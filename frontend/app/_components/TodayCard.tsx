"use client";
// 오늘 할 일 (C-06 홈 UI, 12/10 LSY 임시 UI 담당). 맨 위에 마감일·공휴일 한 줄(KHW DeadlineLine).
// 마감일 17시 전: 자료 선별 단계 안내. 마감일 17시 이후(또는 마감일이 지났고 마감 전): 메일 발송 준비 알약.
// 스케줄러는 없다. 시각과 초안 유무로 카드 내용만 바뀐다. 자동 수집 줄은 LSH 자동 수집 API가 dev에 들어온 뒤 붙인다.
import Link from "next/link";
import { color } from "../../components/ui/tokens";
import type { RunStatus } from "../../lib/types/core";
import { DeadlineLine } from "./DeadlineLine";

const TEXT = {
  today: "오늘 할 일",
  reviewLeft: (n: number) => `검토 필요 ${n}건이 남았어요`,
  reviewNone: "검토할 자료가 없어요",
  reviewHelp: "17시까지 올라온 글이 이번 주에 들어가요 · 자료 선별·고객사 매칭에서 확인해요",
  mailTitle: "메일 발송 준비",
  mailHelp: "승인한 메일을 메일 프로그램에서 예약하고, 아래 마감 칸에서 체크해요",
  noDraft: "아직 메일 초안이 없어요 · 보고서·메일에서 만들어요",
  approved: (a: number, t: number) => `승인 ${a}/${t}`,
  sent: (a: number, t: number) => `예약 확인 ${a}/${t}`,
  warn: (n: number) => `메일 경고 ${n}건`,
  openDrafts: "보고서·메일 ›",
};

/** 메일 발송 준비로 바꿀 때인가: 마감일 17시 이후, 또는 마감일이 지났는데 마감 전 */
export function isMailTime(status: RunStatus, now: Date = new Date()): boolean {
  const end = status.run.shown_end.slice(0, 10);
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  if (today > end) return true;
  return today === end && now.getHours() >= 17;
}

function Chip({ text, done, warn }: { text: string; done?: boolean; warn?: boolean }) {
  const fg = warn ? color.warning : done ? "#fff" : "#0a4179";
  const bg = warn ? "#fdf6ec" : done ? "#0a4179" : "#e6f1fc";
  return (
    <span style={{ fontSize: 14, fontWeight: 700, color: fg, background: bg, padding: "5px 12px", borderRadius: 999 }}>{text}</span>
  );
}

export function TodayCard({ status, onChanged }: { status: RunStatus; onChanged: () => Promise<void> | void }) {
  const c = status.counts;
  const mail = isMailTime(status);
  const total = c.drafts;
  const ok = c.approved + c.sent;
  return (
    <section className="white-card today-card" aria-label={TEXT.today} style={{ marginBottom: 16 }}>
      {!status.run.closed_at && (
        <div className="today-dline" style={{ borderBottom: `1px dashed ${color.border}` }}>
          <DeadlineLine runId={status.run.id} onChanged={onChanged} />
        </div>
      )}
      <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 320px" }}>
          <p style={{ margin: 0, fontSize: 12, fontWeight: 700, color: "#0a4179" }}>{TEXT.today}</p>
          {mail ? (
            <>
              <h2 style={{ margin: "4px 0 6px", fontSize: 22 }}>{TEXT.mailTitle}</h2>
              {total === 0 ? (
                <p style={{ margin: 0, color: color.muted, fontSize: 14 }}>{TEXT.noDraft}</p>
              ) : (
                <>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", margin: "4px 0 6px" }}>
                    <Chip text={TEXT.approved(ok, total)} done={ok === total} />
                    <Chip text={TEXT.sent(c.sent, total)} done={c.sent === total} />
                    {c.draft_warnings > 0 && <Chip text={TEXT.warn(c.draft_warnings)} warn />}
                  </div>
                  <p style={{ margin: 0, color: color.muted, fontSize: 14 }}>{TEXT.mailHelp}</p>
                </>
              )}
            </>
          ) : (
            <>
              <h2 style={{ margin: "4px 0 6px", fontSize: 22 }}>
                {c.review_needed > 0 ? TEXT.reviewLeft(c.review_needed) : TEXT.reviewNone}
              </h2>
              <p style={{ margin: 0, color: color.muted, fontSize: 14 }}>{TEXT.reviewHelp}</p>
            </>
          )}
        </div>
        {/* 12/10: 수집 칸의 [자료 선별·고객사 매칭 열기]는 뺐다. [다시 수집](남색)은 LSH 자동 수집 API가 dev에 들어온 뒤 붙인다 */}
        {mail && (
          <Link href="/drafts/" className="button-link" style={{ background: "#0a4179", boxShadow: "none" }}>
            {TEXT.openDrafts}
          </Link>
        )}
      </div>
    </section>
  );
}
