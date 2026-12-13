"use client";
// 검증 (B2-06, KHW). DESIGN.md 9장. 비교·계산만 한다(메일·발송과 무관).

import { useCallback, useEffect, useState } from "react";
import { RunGate } from "../../components/ui/RunGate";
import { color } from "../../components/ui/tokens";
import { getEval } from "../../lib/api/b2/evaluate";
import type { EvalOut, GoldenInfo } from "../../lib/types/b2";
import type { EvalResult, Run } from "../../lib/types/core";
import { EvalRunner } from "./_components/EvalRunner";
import { ExtractTable } from "./_components/ExtractTable";
import { MetricTable } from "./_components/MetricTable";
import { MissTabs } from "./_components/MissTabs";
import { VerdictTable } from "./_components/VerdictTable";

const TEXT = {
  title: "검증",
  devOnly: "개발용 화면이에요. 12/3 결정으로 담당자 단계(단계 바·메뉴)에서는 뺐고, 주소로만 열려요.",
  compared: "비교한 과거 보고서:",
  virtualNote: "가상 정답 자료로 계산 흐름을 확인하는 단계입니다. 숫자는 실제 성능이 아닙니다(실제 과거 보고서는 SAMC 전달 대기).",
  metrics: "지표",
  verdicts: "항목별 판정 (정답 ↔ 우리 결과)",
  extraction: "추출 정확성",
  misses: "누락·과다·틀린 판단",
  detailOnlyAfterRun: "항목별 판정과 추출 정확성은 저장 칸이 없어 [검증 실행]을 누른 직후에만 보입니다.",
  customerIds: "고객사는 가명 ID(C001 등)로 표시합니다.",
};

const card = { background: color.card, borderRadius: 20, padding: 20, marginBottom: 16 } as const;

function Body({ run }: { run: Run }) {
  const [result, setResult] = useState<EvalResult | null>(null);
  const [detail, setDetail] = useState<EvalOut | null>(null);
  const [goldens, setGoldens] = useState<GoldenInfo[]>([]);

  useEffect(() => {
    getEval(run.id).then(setResult).catch(() => setResult(null));
  }, [run.id]);

  const onResult = useCallback((r: EvalOut) => {
    setResult(r);
    setDetail(r);
  }, []);
  const onGoldens = useCallback((g: GoldenInfo[]) => setGoldens(g), []);

  const golden = goldens.find((g) => g.id === result?.golden_week);
  return (
    <>
      <p style={{ color: color.muted }}>ⓘ {TEXT.devOnly}</p>
      <EvalRunner run={run} onResult={onResult} onGoldens={onGoldens} />
      {result && (
        <>
          <p>
            {TEXT.compared}{" "}
            {golden ? `${golden.week_label} (${golden.period_start} ~ ${golden.period_end})` : result.golden_week}
          </p>
          {golden?.virtual && <p style={{ color: color.warning }}>⚠ {TEXT.virtualNote}</p>}
          <section style={card}>
            <h2 className="section-label">{TEXT.metrics}</h2>
            <MetricTable result={result} detail={detail} />
          </section>
          {detail ? (
            <>
              <section style={card}>
                <h2 className="section-label">{TEXT.verdicts}</h2>
                <div style={{ overflowX: "auto" }}>
                  <VerdictTable items={detail.items} />
                </div>
                <p style={{ color: color.muted, fontSize: 13 }}>{TEXT.customerIds}</p>
              </section>
              <section style={card}>
                <h2 className="section-label">{TEXT.extraction}</h2>
                <ExtractTable rows={detail.extraction} />
              </section>
            </>
          ) : (
            <p style={{ color: color.muted }}>{TEXT.detailOnlyAfterRun}</p>
          )}
          <section style={card}>
            <h2 className="section-label">{TEXT.misses}</h2>
            <MissTabs result={result} />
          </section>
        </>
      )}
    </>
  );
}

export default function EvaluatePage() {
  return <RunGate title={TEXT.title}>{(run) => <Body run={run} />}</RunGate>;
}
