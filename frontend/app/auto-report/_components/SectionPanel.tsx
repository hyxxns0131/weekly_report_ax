"use client";
// 메일 섹션 4개: 부적합 · 통관단계 검사지시 · 법령 · 검역 정보. 보고서·메일 탭 [메일 만들기]와 같다
// (12/11 HS): 내용이 없는 섹션과 담당자가 [이번 주 빼기]한 섹션은 메일에서 빠진다.

import { useEffect, useState } from "react";
import { Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import { getSectionCounts, getSectionOrder } from "../../../lib/api/b2/report";
import type { SectionId } from "../../../lib/types/b2";
import type { SelectedMail } from "./MailResults";
import { countSections, SECTION_NAMES as NAMES } from "./mailSections";

// 12/11 HS: 담당자용과 고객사 메일은 섹션 내용이 다르다(예: 법령은 담당자용엔 모두, A사엔 A사가 받는 것만).
// 아래에서 메일을 고르면 그 메일 본문 기준으로 센다. 고른 메일이 없으면 이번 주 전체(담당자용 기준).
export function SectionPanel({ runId, reload, mail }: { runId: number; reload: number; mail?: SelectedMail | null }) {
  const [order, setOrder] = useState<SectionId[]>(["unfit", "inspection", "law", "tip"]);
  const [dropped, setDropped] = useState<SectionId[]>([]);
  const [counts, setCounts] = useState<Partial<Record<SectionId, number>> | null>(null);

  useEffect(() => {
    getSectionOrder(runId)
      .then((o) => {
        setOrder(o.order);
        setDropped(o.dropped ?? []);
      })
      .catch(() => undefined);
    getSectionCounts(runId)
      .then((c) => setCounts(c.counts))
      .catch(() => setCounts(null));
  }, [runId, reload]);

  const mine = mail ? countSections(mail.body) : null;
  let n = 0;
  return (
    <>
    {mail && (
      <div style={{ fontSize: 12, color: color.muted, margin: "0 0 6px" }}>
        아래에서 고른 메일 기준: <b style={{ color: color.text }}>{mail.label}</b>
      </div>
    )}
    <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: 10, marginBottom: 14 }}>
      {order.map((sid) => {
        const out = dropped.includes(sid);
        const c = mine ? mine[sid] : counts?.[sid];
        const absent = mine ? !(sid in mine) : !!counts;
        const skip = out || (!!mine && absent); // 메일 번호는 그 메일에 있는 섹션만 센다
        if (!skip) n += 1;
        return (
          <div
            key={sid}
            style={{
              border: `1px solid ${color.border}`,
              borderRadius: 12,
              padding: 12,
              background: out ? "#f6f8fb" : color.surface,
              opacity: out ? 0.7 : 1,
            }}
          >
            <div style={{ fontWeight: 700, fontSize: 14 }}>
              {out ? "빠짐" : skip ? "–" : `${n}.`} {NAMES[sid]}
            </div>
            <div style={{ marginTop: 6 }}>
              {out ? (
                <Badge tone="muted">담당자가 이번 주 뺌</Badge>
              ) : c ? (
                <Badge tone="success">메일에 들어감 · {c}건</Badge>
              ) : mine && !absent ? (
                <Badge tone="success">메일에 들어감</Badge>
              ) : absent ? (
                <Badge tone="muted">{mine ? "이 메일에는 없음" : "이번 주 내용 없음 → 메일에서 빠짐"}</Badge>
              ) : (
                <Badge tone="muted">메일을 만들면 보여요</Badge>
              )}
            </div>
          </div>
        );
      })}
    </div>
    </>
  );
}
