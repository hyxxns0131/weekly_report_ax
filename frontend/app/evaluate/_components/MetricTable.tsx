// B2-06 지표 표 (KHW). F1은 저장된 정밀도·재현율로 화면에서 계산한다.
import { type Column, Table } from "../../../components/ui/Table";
import { color } from "../../../components/ui/tokens";
import type { EvalOut } from "../../../lib/types/b2";
import type { EvalResult } from "../../../lib/types/core";
import { f1, fmt } from "./format";

const nowrap = { whiteSpace: "nowrap" } as const;

type Row = { name: string; value: string; help: string; target?: boolean };

export function MetricTable({ result, detail }: { result: EvalResult; detail: EvalOut | null }) {
  const rows: Row[] = [
    { target: true, name: "선별 재현율(누락)", value: fmt(result.selection_recall), help: "정답 항목 중 우리가 찾은 비율. 낮으면 놓친 항목이 많다. '검토 필요'도 찾은 것으로 센다" },
    { target: true, name: "선별 정밀도(과다)", value: fmt(result.selection_precision), help: "우리가 '관련'으로 고른 것 중 정답에 있는 비율. 낮으면 필요 없는 항목이 많다" },
    { target: true, name: "선별 F1", value: fmt(f1(result.selection_precision, result.selection_recall)), help: "재현율과 정밀도를 하나로 합친 점수" },
    { target: true, name: "고객사 판단 재현율", value: fmt(result.match_recall), help: "찾은 항목에서 정답 고객사 중 우리가 맞힌 비율 (공통 안내 제외)" },
    { target: true, name: "고객사 판단 정밀도", value: fmt(result.match_precision), help: "우리가 고른 고객사 중 정답에 있는 비율" },
    { target: true, name: "고객사 판단 F1", value: fmt(f1(result.match_precision, result.match_recall)), help: "재현율과 정밀도를 하나로 합친 점수" },
    { name: "검토 필요 비율", value: fmt(result.review_needed_ratio), help: "이번 주 전체 항목 중 '검토 필요'로 남은 비율. 높으면 담당자 일이 많다" },
    { name: "처리 시간", value: result.elapsed_sec === null ? "—" : `${result.elapsed_sec}초`, help: "b1 결과를 읽고 비교하는 데 걸린 시간" },
  ];
  if (detail) {
    rows.push(
      { name: "추출 정밀도", value: fmt(detail.extract_precision), help: "뽑은 칸(원산지·제조사·식품유형·제품명) 중 정답과 같은 비율" },
      { name: "추출 재현율", value: fmt(detail.extract_recall), help: "정답에 있는 칸 중 맞게 뽑은 비율 (빈칸은 못 뽑은 것)" },
      { name: "추출 F1", value: fmt(f1(detail.extract_precision, detail.extract_recall)), help: "재현율과 정밀도를 하나로 합친 점수" },
    );
  }
  const columns: Column<Row>[] = [
    { key: "n", header: "지표", render: (r) => <span style={nowrap}>{r.name}</span> },
    { key: "v", header: "이번", render: (r) => <strong style={nowrap}>{r.value}</strong> },
    { key: "t", header: "목표", render: (r) => <span style={nowrap}>{r.target ? "확인 필요" : ""}</span> },
    { key: "h", header: "뜻", render: (r) => <span style={{ color: color.muted, fontSize: 13 }}>{r.help}</span> },
  ];
  return <Table columns={columns} rows={rows} rowKey={(r) => r.name} />;
}
