// ? 말풍선에 붙이는 규칙 설명 (LSH, /collect). 근거 문장(ai_reason, tip) 위에 "어떤 규칙으로 정했는지"를 한 줄로 보여 준다.
// 규칙 원본: backend/app/b1_select/classify/keyword_rules.py (선별 Q1~Q4), backend/app/b1_select/match/rules/ (고객사 판단).

export const SELECT_RULE_GUIDE: Record<string, string> = {
  Q1: "Q1 목록 출처(부적합·검사지시)면 관련. 제외 단어만 있고 식품 단어가 없으면 검토 필요",
  Q2: "Q2 제외 단어(의약품·화장품 등)면 무관. 식품 단어가 같이 있으면 검토 필요",
  Q3: "Q3 강한 단어(수입식품·검사지시 등)면 관련. 약한 단어(수입·통관)는 식품 단어와 같이 있을 때만 관련",
  Q4: "Q4 위 조건에 안 걸리면 검토 필요 (누락 방지)",
};

export const MATCH_RULE_GUIDE: Record<string, string> = {
  maker: "제조사 일치: 회사 꼬리(Co., Ltd., 주식회사 등)를 빼고 비교 → 높음",
  hs_code: "HS 코드 일치 → 높음",
  origin_food_type: "원산지 + 식품유형이 고객사 키워드와 둘 다 맞음 → 높음",
  food_type_parent: "원산지만 맞고 식품유형은 상위 분류만 맞음 → 검토 필요",
  food_type_only: "식품유형만 맞음 (원산지를 모르거나 다름) → 검토 필요",
};

// 고객사 판단 ? 말풍선 (② 확인·수정 카드). 근거 문장 형식은 backend match/reason.py·router.py.
const MATCH_ORDER =
  "판단 순서: 같은 제조사 → HS 코드 → 원산지+식품유형 → 상위 분류 → 식품유형만 → 담당자 키워드. 먼저 맞은 규칙 하나로 정합니다";
const MATCH_LEVEL = "신뢰도 높음 = ✔ 관련, 중간 = △ 검토 필요. 담당자가 추가·제외하면 그 값이 우선입니다";

type MatchLike = {
  rule: string;
  reason: string;
  confidence: string;
  ai_matched: boolean;
  final_matched: boolean | null;
};

export function matchTipLines(m: MatchLike): string[] {
  if (m.reason === "담당자가 직접 추가") {
    return ["✋ 담당자가 [+ 고객사 추가]로 직접 넣은 고객사입니다. AI 판단 근거는 없습니다", MATCH_LEVEL];
  }
  let how = MATCH_RULE_GUIDE[m.rule] ?? "";
  if (m.reason.startsWith("담당자 키워드 '")) {
    how = "담당자 키워드: 고객사 등록에서 넣은 단어가 제품명·식품유형·본문에 나옴 → 검토 필요";
  } else if (m.reason.includes("원산지 다름")) {
    how = "식품유형은 같지만 원산지가 고객사 수입 이력(CI 통화로 추정)과 다름 → 검토 필요";
  } else if (m.reason.includes("상위 품목")) {
    how = "고객사 등록 품목의 상위 품목만 같음 → 검토 필요";
  }
  const lines = [`📐 ${how}`, `🧾 근거: ${m.reason}`];
  if (m.final_matched === false) lines.push("담당자가 이 고객사를 제외했습니다");
  return [...lines, MATCH_ORDER, MATCH_LEVEL];
}

/** ai_reason 앞의 "Qn"으로 규칙 설명을 찾는다. 없으면 빈 문자열 */
export function selectRuleGuide(reason: string): string {
  const q = reason.match(/^(Q[1-4])\b/)?.[1];
  return q ? (SELECT_RULE_GUIDE[q] ?? "") : "";
}
