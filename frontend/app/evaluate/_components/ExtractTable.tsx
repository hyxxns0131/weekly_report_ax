// B2-06 추출 정확성 표 (KHW). 찾은 항목에서 정답에 값이 있는 칸만 센다.
import { type Column, Table } from "../../../components/ui/Table";
import type { FieldScore } from "../../../lib/types/b2";
import { fmt } from "./format";

export function ExtractTable({ rows }: { rows: FieldScore[] }) {
  const columns: Column<FieldScore>[] = [
    { key: "f", header: "칸", render: (r) => r.field },
    { key: "tp", header: "맞게 뽑음", render: (r) => r.tp },
    { key: "fp", header: "다르게 뽑음", render: (r) => r.fp },
    { key: "empty", header: "빈칸", render: (r) => r.fn - r.fp },
    { key: "acc", header: "맞힌 비율", render: (r) => fmt(r.tp + r.fn ? r.tp / (r.tp + r.fn) : null) },
  ];
  return <Table columns={columns} rows={rows} rowKey={(r) => r.field} />;
}
