"use client";
// 설정 (B1-15, LSH). DESIGN.md 7장.
// 12-03: "고객사 · 품목"은 자료 선별 탭(/collect, 수집·분석 아래)으로 옮겼다. 여기에는 출처만 남는다.

import Link from "next/link";
import { AiStatusBar } from "../../components/ui/AiStatusBar";
import { color } from "../../components/ui/tokens";
import { SourceSettings } from "./_components/SourceSettings";

const TEXT = {
  title: "설정",
  moved: "고객사 등록·키워드는 자료 선별 탭으로 옮겼습니다 →",
};

export default function SettingsPage() {
  return (
    <>
      <h1 style={{ fontSize: 22 }}>{TEXT.title}</h1>
      <AiStatusBar usage="AI 회사·모델은 여기서 바꾸면 모든 탭에 같이 적용됩니다. 키는 .env에만 넣습니다" />
      <p style={{ margin: "0 0 12px", color: color.muted }}>
        <Link href="/collect/">{TEXT.moved}</Link>
      </p>
      <SourceSettings />
    </>
  );
}
