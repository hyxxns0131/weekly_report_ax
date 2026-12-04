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
// 12-04: 고객사 줄 아래 회색 근거 줄을 없애고 말풍선에 [근거 문장, 📐 짧은 판단 근거]만 둔다.
const TIP = {
  manual: "✋ 담당자가 [+ 고객사 추가]로 넣음",
  excluded: "✖ 담당자가 제외함",
  keyword: "📐 담당자가 등록한 단어가 나옴 → 검토 필요",
  originDiff: "📐 식품유형은 같고 원산지가 다름 → 검토 필요",
  parent: "📐 상위 품목만 같음 → 검토 필요",
  maker: "📐 제조사가 같음 → 관련",
  hs: "📐 HS 코드가 같음 → 관련",
  both: (kind: string) => `📐 원산지와 ${kind}이 둘 다 고객사 키워드와 맞음 → 관련`,
  parentRule: "📐 원산지는 맞고 식품유형은 상위 분류만 맞음 → 검토 필요",
  only: (kind: string) => `📐 ${kind}만 맞음 (원산지 모름·구분 없음) → 검토 필요`,
};

type MatchLike = {
  rule: string;
  reason: string;
  confidence: string;
  ai_matched: boolean;
  final_matched: boolean | null;
};

export function matchTipLines(m: MatchLike): string[] {
  if (m.reason === "담당자가 직접 추가") return [TIP.manual];
  const kind = m.reason.includes("재질 '") ? "재질" : "식품유형";
  let how: string;
  if (m.reason.startsWith("담당자 키워드 '")) how = TIP.keyword;
  else if (m.reason.includes("원산지 다름")) how = TIP.originDiff;
  else if (m.reason.includes("상위 품목")) how = TIP.parent;
  else if (m.rule === "maker") how = TIP.maker;
  else if (m.rule === "hs_code") how = TIP.hs;
  else if (m.rule === "origin_food_type") how = TIP.both(kind);
  else if (m.rule === "food_type_parent") how = TIP.parentRule;
  else how = TIP.only(kind);
  const lines = [m.reason, how];
  if (m.final_matched === false) lines.push(TIP.excluded);
  return lines;
}

/** ai_reason 앞의 "Qn"으로 규칙 설명을 찾는다. 없으면 빈 문자열 */
export function selectRuleGuide(reason: string): string {
  const q = reason.match(/^(Q[1-4])\b/)?.[1];
  return q ? (SELECT_RULE_GUIDE[q] ?? "") : "";
}
