"use client";
// 보고서·메일 화면의 작은 AI 상태 배지 (KHW).
// 담당자에게는 "AI를 지금 쓸 수 있는지"만 보여 준다. 키·모델·연결 검사는 연결 설정 화면(/connections)에서만 다룬다.
// B2에서 AI는 오늘의 팁 초안에만 쓴다. 메일 초안은 규칙으로 만든다.

import { useEffect, useState } from "react";
import { Badge } from "../../../components/ui/Badge";
import type { Tone } from "../../../components/ui/tokens";
import { getAiStatus } from "../../../lib/api/core";
import type { AiState } from "../../../lib/types/core";

const TEXT = {
  on: "AI 사용 중",
  off: "AI 꺼짐",
  unavailable: "AI 사용 불가",
  hintOn: "오늘의 팁 초안을 AI가 씁니다. 메일 초안은 규칙으로 만듭니다.",
  hintOff: "AI 없이 규칙으로만 만듭니다. 오늘의 팁 문장은 직접 다듬어 주세요.",
  hintUnavailable: "AI를 쓸 수 없어 규칙 초안으로 대신합니다. 계속되면 관리자에게 알려 주세요.",
};

const VIEW: Record<AiState, { tone: Tone; label: string; hint: string }> = {
  ok: { tone: "success", label: TEXT.on, hint: TEXT.hintOn },
  ready: { tone: "success", label: TEXT.on, hint: TEXT.hintOn },
  off: { tone: "muted", label: TEXT.off, hint: TEXT.hintOff },
  no_key: { tone: "warning", label: TEXT.unavailable, hint: TEXT.hintUnavailable },
  no_model: { tone: "warning", label: TEXT.unavailable, hint: TEXT.hintUnavailable },
  error: { tone: "warning", label: TEXT.unavailable, hint: TEXT.hintUnavailable },
};

export function AiUseBadge() {
  const [state, setState] = useState<AiState | null>(null);

  useEffect(() => {
    getAiStatus()
      .then((s) => setState(s.state))
      .catch(() => setState("error"));
  }, []);

  if (state === null) return null;
  const v = VIEW[state];
  return (
    <span title={v.hint}>
      <Badge tone={v.tone}>{v.label}</Badge>
    </span>
  );
}
