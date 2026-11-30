// B2-06 항목별 판정 표 (KHW). 검증 방안 문서의 골든 데이터셋 표(기대 결과 ↔ AI 결과 → 판정) 모양.
import { Badge } from "../../../components/ui/Badge";
import { type Column, Table } from "../../../components/ui/Table";
import { color } from "../../../components/ui/tokens";
import type { ItemVerdict } from "../../../lib/types/b2";
import type { Label } from "../../../lib/types/core";
import { verdictTone } from "./format";

const LABEL: Record<Label, string> = { relevant: "관련", irrelevant: "무관", review_needed: "검토 필요" };
const ids = (xs: string[]) => (xs.length ? xs.join(", ") : "—");

export function VerdictTable({ items }: { items: ItemVerdict[] }) {
  const columns: Column<ItemVerdict>[] = [
    { key: "g", header: "정답 항목", render: (v) => v.product },
    {
      key: "m",
      header: "우리 항목",
      render: (v) =>
        v.matched ? (
          <>
            {v.matched}
            {v.our_label && <span style={{ color: color.muted }}> · {LABEL[v.our_label]}</span>}
          </>
        ) : (
          <span style={{ color: color.muted }}>못 찾음</span>
        ),
    },
    { key: "gc", header: "정답 고객사", render: (v) => ids(v.golden_customers) },
    { key: "oc", header: "우리 고객사", render: (v) => ids(v.our_customers) },
    { key: "v", header: "판정", render: (v) => <Badge tone={verdictTone(v.verdict)}>{v.verdict}</Badge> },
    {
      key: "t",
      header: "원인",
      render: (v) =>
        v.tags.length ? (
          <span style={{ display: "inline-flex", gap: 4, flexWrap: "wrap" }}>
            {v.tags.map((t) => <Badge key={t} tone="warning">{t}</Badge>)}
          </span>
        ) : (
          "—"
        ),
    },
  ];
  return <Table columns={columns} rows={items} rowKey={(v) => v.ref} />;
}
