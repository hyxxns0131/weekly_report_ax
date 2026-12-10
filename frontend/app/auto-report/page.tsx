"use client";
// 보고서 자동 생성 (KHS, 12/10 추가). 화면 내용은 아직 없다. 기능을 정하면 여기에 붙인다.

import { color } from "../../components/ui/tokens";

const TEXT = {
  title: "보고서 자동 생성",
  empty: "준비 중인 화면입니다.",
};

export default function AutoReportPage() {
  return (
    <>
      <h1 style={{ fontSize: 22 }}>{TEXT.title}</h1>
      <p style={{ color: color.muted }}>{TEXT.empty}</p>
    </>
  );
}
