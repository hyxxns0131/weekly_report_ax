"use client";
// 메일 섹션 4개: 부적합 · 통관단계 검사지시 · 법령 · 검역 정보. 보고서 자동 생성은 4개를 모두 넣는다
// (내용이 없으면 "해당 없음" 문장). 담당자가 보고서·메일 탭에서 [이번 주 빼기]한 섹션만 빠진다.

import { useEffect, useState } from "react";
import { Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import { getSectionCounts, getSectionOrder } from "../../../lib/api/b2/report";
import type { SectionId } from "../../../lib/types/b2";

const NAMES: Record<SectionId, string> = {
  unfit: "수입식품 부적합 내역",
  inspection: "통관단계 검사지시 안내",
  law: "주간 법령 개정 소식",
  tip: "주간 검역 정보 안내",
};

export function SectionPanel({ runId, reload }: { runId: number; reload: number }) {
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

  let n = 0;
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: 10, marginBottom: 14 }}>
      {order.map((sid) => {
        const out = dropped.includes(sid);
        const c = counts?.[sid];
        if (!out) n += 1;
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
              {out ? "빠짐" : `${n}.`} {NAMES[sid]}
            </div>
            <div style={{ marginTop: 6 }}>
              {out ? (
                <Badge tone="muted">담당자가 이번 주 뺌</Badge>
              ) : c ? (
                <Badge tone="success">메일에 들어감 · {c}건</Badge>
              ) : counts ? (
                <Badge tone="warning">내용 없음 → "해당 없음" 문장으로 들어감</Badge>
              ) : (
                <Badge tone="muted">메일을 만들면 보여요</Badge>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
