"use client";
// 오늘 할 일 (C-06 홈 UI, 12/10 LSY 임시 UI 담당). 맨 위에 마감일·공휴일 한 줄(KHW DeadlineLine).
// 마감일 17시 전: 자료 선별 단계 안내. 마감일 17시 이후(또는 마감일이 지났고 마감 전): 메일 발송 준비 알약.
// 스케줄러는 없다. 시각과 초안 유무로 카드 내용만 바뀐다. 자동 수집 줄은 LSH 자동 수집 API가 dev에 들어온 뒤 붙인다.
// 12/11 HS 시안: 편지 봉투 앞면처럼. 항공우편 테두리 + SAMC 우표(그 주 주차) + 소인(마감일) + 받는 곳(보낼 메일).
import Link from "next/link";
import { useEffect, useState } from "react";
import { color } from "../../components/ui/tokens";
import { getCloseCheck } from "../../lib/api/core";
import type { CloseMail, RunStatus } from "../../lib/types/core";
import { DeadlineLine } from "./DeadlineLine";

const TEXT = {
  today: "오늘 할 일",
  reviewLeft: (n: number) => `검토 필요 ${n}건이 남았어요`,
  reviewNone: "검토할 자료가 없어요",
  reviewHelp: "17시까지 올라온 글이 이번 주에 들어가요 · 자료 선별·고객사 매칭에서 확인해요",
  mailTitle: "메일 발송 준비",
  noDraft: "아직 메일 초안이 없어요 · 보고서·메일에서 만들어요",
  approved: (a: number, t: number) => `승인 ${a}/${t}`,
  sent: (a: number, t: number) => `예약 확인 ${a}/${t}`,
  warn: (n: number) => `메일 경고 ${n}건`,
  openDrafts: "보고서·메일 ›",
  to: "받는 곳",
  toStaff: (n: number) => `담당자 ${n}`,
  toCustomers: (n: number) => `고객사 ${n}곳`,
  postmark: "마감일",
};

/** 메일 발송 준비로 바꿀 때인가: 마감일 17시 이후, 또는 마감일이 지났는데 마감 전 */
export function isMailTime(status: RunStatus, now: Date = new Date()): boolean {
  const end = status.run.shown_end.slice(0, 10);
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  if (today > end) return true;
  return today === end && now.getHours() >= 17;
}

function Chip({ text, done, warn }: { text: string; done?: boolean; warn?: boolean }) {
  const fg = warn ? color.warning : done ? "#fff" : color.primary;
  const bg = warn ? "#fdf6ec" : done ? color.primary : color.primarySoft;
  return (
    <span className="letter-chip" style={{ color: fg, background: bg }}>{text}</span>
  );
}

/** "2026년 12월 2주차" → "2026 · 12월 2주차" (우표 아래 글자) */
function stampLabel(weekLabel: string): string {
  return weekLabel.replace(/^(\d{4})년\s*/, "$1 · ");
}

/** "2026-12-11" → "2026.12.11" (소인 날짜) */
function dotted(iso: string): string {
  return iso.slice(0, 10).replace(/-/g, ".");
}

/** 받는 곳: 보낼 메일(담당자용·고객사별) 수와 고객사 이름 */
function recipients(mails: CloseMail[], names: Record<string, string>): string {
  const staff = mails.filter((m) => m.kind === "staff_summary").length;
  const ids = mails.filter((m) => m.kind !== "staff_summary").map((m) => m.customer_id ?? "");
  const parts: string[] = [];
  if (staff) parts.push(TEXT.toStaff(staff));
  if (ids.length) parts.push(TEXT.toCustomers(ids.length));
  const list = ids.length ? ` (${ids.map((id) => names[id] ?? id).join(" · ")})` : "";
  return parts.join(" · ") + list;
}

export function TodayCard({
  status,
  names,
  onChanged,
}: {
  status: RunStatus;
  names: Record<string, string>;
  onChanged: () => Promise<void> | void;
}) {
  const c = status.counts;
  const run = status.run;
  const mail = isMailTime(status);
  const total = c.drafts;
  const ok = c.approved + c.sent;
  // 받는 곳은 마감 체크리스트와 같은 목록(보낼 메일 하나씩)에서 센다
  const [mails, setMails] = useState<CloseMail[] | null>(null);
  useEffect(() => {
    if (!mail || total === 0) {
      setMails(null);
      return;
    }
    let alive = true;
    getCloseCheck(run.id)
      .then((r) => alive && setMails(r.mails))
      .catch(() => alive && setMails(null));
    return () => {
      alive = false;
    };
  }, [mail, total, run.id, c.approved, c.sent]);

  return (
    <section className="airmail" aria-label={TEXT.today}>
      <div className="letter">
        {!run.closed_at && (
          <div className="today-dline letter-dline">
            <DeadlineLine runId={run.id} onChanged={onChanged} />
          </div>
        )}
        <div className="letter-row">
          <div className="letter-body">
            <p className="letter-kicker">{TEXT.today}</p>
            {mail ? (
              <>
                <h2 className="letter-title">{TEXT.mailTitle}</h2>
                {total === 0 ? (
                  <p className="letter-help">{TEXT.noDraft}</p>
                ) : (
                  <>
                    {mails && mails.length > 0 && (
                      <p className="letter-to">
                        <span>{TEXT.to}</span>
                        {recipients(mails, names)}
                      </p>
                    )}
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10 }}>
                      <Chip text={TEXT.approved(ok, total)} done={ok === total} />
                      <Chip text={TEXT.sent(c.sent, total)} done={c.sent === total} />
                      {c.draft_warnings > 0 && <Chip text={TEXT.warn(c.draft_warnings)} warn />}
                    </div>
                  </>
                )}
              </>
            ) : (
              <>
                <h2 className="letter-title">{c.review_needed > 0 ? TEXT.reviewLeft(c.review_needed) : TEXT.reviewNone}</h2>
                <p className="letter-help">{TEXT.reviewHelp}</p>
              </>
            )}
          </div>
          <div className="letter-side">
            {/* 우표(SAMC 로고 + 그 주 주차)와 소인(마감일). 꾸밈이라 읽기 프로그램에는 숨긴다 */}
            <div className="letter-post" aria-hidden>
              <div className="postmark">
                <span>SAMC</span>
                <b>{dotted(run.shown_end)}</b>
                <span>{TEXT.postmark}</span>
              </div>
              <div className="stamp-edge">
                <div className="stamp">
                  <img src="/samc_mark.png" alt="" />
                  <span>{stampLabel(run.week_label)}</span>
                </div>
              </div>
            </div>
            {mail && (
              <Link href="/drafts/" className="button-link letter-btn">
                {TEXT.openDrafts}
              </Link>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
