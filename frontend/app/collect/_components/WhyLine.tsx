// 고객사 카드 안 한 줄 (LSH, /collect). "왜 이 고객사에 이 정보를?"을 한눈에.
//   1줄: [부적합] 꼬리표 + 제품명(줄바꿈 허용)                         ?
//   2줄: 항목 정보 칩 (🌏 나라 · 📦 식품유형/재질 · 🏭 제조사). 근거가 된 칩만 색으로 강조
//   3줄: 근거 칸 = 규칙 이름 + "항목 값 ↔ 고객사 값". 확정은 초록, 검토 필요는 주황
// 근거 값은 판단 결과(rule·reason)와 추출 정보에서 만든다. 원문에 없는 값은 만들지 않는다.
import type { CSSProperties } from "react";
import { color, space } from "../../../components/ui/tokens";
import type { CustomerSetting } from "../../../lib/types/b1";
import { HelpTip } from "./HelpTip";
import { type Line, type LineCustomer, lineTips } from "./OneClickResult";

const TEXT = {
  sure: "관련",
  review: "검토 필요",
  maker: "같은 제조사",
  hs: "같은 HS 코드",
  sameMaterial: "같은 재질",
  sameFood: "같은 식품유형",
  product: "입력한 품목에 속함",
  productGroup: "입력한 상위 품목만 같음",
  parent: "상위 분류만 같음",
  foodOnly: (kind: string) => `${kind}만 같음`,
  body: "본문에 키워드 언급",
  history: "수입 이력",
  keyword: (kind: string) => `${kind} 키워드`,
  input: "입력 품목",
  country: "원산지",
  open: "원문",
  keywordHit: "담당자 키워드 일치",
  staffKeyword: "담당자 키워드",
  originDiff: (kind: string) => `${kind}은 같고 원산지 다름`,
  staffAdded: "담당자가 직접 추가",
  staffAddedTheirs: "AI 근거 없음 · 담당자 판단",
};
const STAFF_ADDED = "담당자가 직접 추가"; // backend match/router.py patch_match
const KEYWORD_REASON = "담당자 키워드 '";
const ORIGIN_DIFF = "검토 필요: 원산지 다름"; // backend match/reason.py ORIGIN_DIFF

type Field = "country" | "food" | "maker" | null;
type Why = { icon: string; label: string; ours: string | null; theirs: string | null; field: Field; country: boolean };

const QUOTED = /'([^']+)'/g;

function quoted(text: string): string[] {
  return [...text.matchAll(QUOTED)].map((m) => m[1]);
}

function norm(s: string): string {
  return s.toUpperCase().replace(/[^0-9A-Z가-힣]/g, "");
}

function isContainer(c: CustomerSetting): boolean {
  return c.persona.endsWith("용기 회사");
}

/** 판단 규칙 + 근거 문장 → 화면 근거. 문장 형식은 backend/app/b1_select/match/reason.py. */
export function whyOf(line: Line, lc: LineCustomer, c: CustomerSetting): Why {
  const e = line.item?.extracted ?? null;
  const food = e?.food_type_std ?? e?.food_type_raw ?? null;
  // 근거 문장(backend reason.kind)이 "재질 '…'"/"식품유형 '…'"을 정해 주면 그것을, 없으면 고객사 종류로 (12-04)
  const kind = /재질 '/.test(lc.reason) ? "재질" : /식품유형 '/.test(lc.reason) ? "식품유형" : isContainer(c) ? "재질" : "식품유형";
  const q = quoted(lc.reason);
  // 근거 문장이 원산지로 시작하면 값 위치가 한 칸 밀린다. '전 국가'(예전 문장)는 원산지 일치가 아니다.
  const quotesCountry = lc.reason.startsWith("원산지 '");
  const usesCountry = quotesCountry && q[0] !== "전 국가";
  if (lc.reason === STAFF_ADDED) {
    // 담당자가 [+ 고객사 추가]로 넣은 것: 규칙 칸은 자리값이라 규칙 근거로 보이지 않는다
    return { icon: "✋", label: TEXT.staffAdded, ours: food, theirs: TEXT.staffAddedTheirs, field: null, country: false };
  }
  switch (lc.rule) {
    case "maker": {
      const ours = e?.maker ?? null;
      const theirs = ours ? c.makers.find((m) => norm(m).includes(norm(ours).slice(0, 12)) || norm(ours).includes(norm(m).slice(0, 12))) : undefined;
      return { icon: "🏭", label: TEXT.maker, ours, theirs: `${c.display_name} ${TEXT.history}${theirs ? `: ${theirs}` : ""}`, field: "maker", country: false };
    }
    case "hs_code":
      return { icon: "🔢", label: TEXT.hs, ours: e?.hs_code ?? null, theirs: c.display_name, field: null, country: false };
    case "origin_food_type":
      if (lc.reason.includes("품목 '")) {
        return { icon: "🧾", label: TEXT.product, ours: q[0] ?? food, theirs: `${TEXT.input} '${q[1] ?? ""}'`, field: "food", country: false };
      }
      return {
        icon: "🎯",
        label: kind === "재질" ? TEXT.sameMaterial : TEXT.sameFood,
        ours: q[quotesCountry ? 1 : 0] ?? food,
        theirs: `${c.display_name} ${TEXT.keyword(kind)}`,
        field: "food",
        country: usesCountry,
      };
    case "food_type_parent":
      if (lc.reason.includes("상위 품목 '")) {
        return { icon: "🧾", label: TEXT.productGroup, ours: q[0] ?? food, theirs: `${TEXT.input} '${q[1] ?? ""}'`, field: "food", country: false };
      }
      {
        // "…상위 분류 '조미식품'만 일치: 항목 '산초향미유' ↔ D기업 '향미유'…"
        const at = quotesCountry ? 1 : 0;
        const [parent, ours, theirs] = [q[at], q[at + 1], q[at + 2]];
        return {
          icon: "🔼",
          label: `${TEXT.parent}${parent ? ` (${parent})` : ""}`,
          ours: ours ?? food,
          theirs: theirs ? `${c.display_name} '${theirs}'` : c.display_name,
          field: "food",
          country: usesCountry,
        };
      }
    case "food_type_only":
      if (lc.reason.startsWith(KEYWORD_REASON)) {
        // "담당자 키워드 '전분' 일치 (제품명 · A사) · 검토 필요" (backend match/rules/keyword.py)
        const where = /\((제품명|식품유형|본문)/.exec(lc.reason)?.[1] ?? null;
        return {
          icon: "🔑",
          label: `${TEXT.keywordHit}${where ? ` (${where})` : ""}`,
          ours: q[0] ?? null,
          theirs: `${c.display_name} ${TEXT.staffKeyword}`,
          field: where === "식품유형" ? "food" : null,
          country: false,
        };
      }
      if (lc.reason.includes(ORIGIN_DIFF)) {
        // "식품유형 '카레' 일치 · 검토 필요: 원산지 다름: 항목 '중국' ↔ D기업 '일본'" (backend reason.origin_diff_reason)
        return {
          icon: "🌏",
          label: `${TEXT.originDiff(kind)} (${q[1] ?? "?"} ↔ ${q[2] ?? "?"})`,
          ours: q[0] ?? food,
          theirs: `${c.display_name} ${TEXT.keyword(kind)}`,
          field: "food",
          country: true, // 원산지 칩도 칠해서 "다른 원산지"를 보이게 (검토 필요라 주황)
        };
      }
      return { icon: "≈", label: TEXT.foodOnly(kind), ours: q[0] ?? food, theirs: `${c.display_name} ${TEXT.keyword(kind)}`, field: "food", country: false };
    case "body":
      return { icon: "📄", label: TEXT.body, ours: q[0] ?? null, theirs: `${c.display_name} ${TEXT.keyword(kind)}`, field: null, country: false };
  }
}

function tone(sure: boolean): { fg: string; soft: string } {
  // 옅은 바탕은 토큰 색에 투명도만 더한다 (tokens.ts 색만 쓴다)
  return sure ? { fg: color.success, soft: `${color.success}14` } : { fg: color.warning, soft: `${color.warning}14` };
}

function Chip({ icon, text, hit, sure, title }: { icon: string; text: string; hit: boolean; sure: boolean; title?: string }) {
  const t = tone(sure);
  const style: CSSProperties = {
    display: "inline-flex",
    alignItems: "center",
    gap: 3,
    maxWidth: "100%",
    padding: "0 6px",
    borderRadius: 999,
    border: `1px solid ${hit ? t.fg : color.border}`,
    background: hit ? t.soft : color.frame,
    color: hit ? t.fg : color.text,
    fontWeight: hit ? 700 : 400,
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
  };
  return (
    <small style={style} title={title ?? text}>
      <span aria-hidden>{icon}</span>
      {text}
    </small>
  );
}

function Value({ text, fg }: { text: string; fg: string }) {
  return (
    <span style={{ padding: "0 5px", borderRadius: 4, background: color.surface, border: `1px solid ${fg}`, color: color.text, fontWeight: 700, wordBreak: "break-word" }}>
      {text}
    </span>
  );
}

export function WhyLine({ line, customer }: { line: Line; customer: CustomerSetting }) {
  const lc = line.customers.find((x) => x.id === customer.customer_id);
  if (!lc) return null;
  const why = whyOf(line, lc, customer);
  const sure = lc.sure;
  const t = tone(sure);
  const e = line.item?.extracted ?? null;
  const title = line.item?.raw.title ?? line.text;
  const food = e?.food_type_std ?? e?.food_type_raw ?? null;
  const violation = e?.violation ?? null;
  const facts: { key: Field; icon: string; text: string | null }[] = [
    { key: "country", icon: "🌏", text: e?.origin_country ?? null },
    { key: "food", icon: isContainer(customer) ? "🧪" : "📦", text: food },
    { key: "maker", icon: "🏭", text: e?.maker ?? null },
  ];
  const shown = facts.filter((f): f is { key: Field; icon: string; text: string } => Boolean(f.text));

  return (
    <div style={{ padding: `${space.xs}px 0`, borderBottom: `1px dashed ${color.border}` }}>
      <div style={{ display: "flex", alignItems: "flex-start", gap: space.xs }}>
        <small style={{ fontWeight: 700, whiteSpace: "nowrap", color: color.info }}>{line.tag}</small>
        <small style={{ flex: 1, minWidth: 0, fontWeight: lc.strong ? 700 : 400, wordBreak: "break-word" }}>
          {line.url ? (
            <a href={line.url} target="_blank" rel="noreferrer" style={{ color: color.text }}>
              {title}
            </a>
          ) : (
            title
          )}
        </small>
        <HelpTip lines={lineTips(line, customer.customer_id)} />
      </div>
      {shown.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 4, margin: "3px 0" }}>
          {shown.map((f) => (
            <Chip
              key={f.key}
              icon={f.icon}
              text={f.text}
              hit={f.key === why.field || (f.key === "country" && why.country)}
              sure={sure}
            />
          ))}
        </div>
      )}
      {violation && (
        <small
          style={{ display: "block", color: color.muted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
          title={violation}
        >
          ⚠ {violation}
        </small>
      )}
      <div
        style={{
          marginTop: 3,
          padding: "3px 6px",
          borderLeft: `3px solid ${t.fg}`,
          background: t.soft,
          borderRadius: 4,
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          gap: 4,
        }}
      >
        <small style={{ fontWeight: 700, color: t.fg, whiteSpace: "nowrap" }}>
          {sure ? "✔" : "△"} {why.icon} {why.label}
        </small>
        {(why.ours || why.theirs) && (
          <small style={{ display: "inline-flex", flexWrap: "wrap", alignItems: "center", gap: 4 }}>
            {why.ours && <Value text={why.ours} fg={t.fg} />}
            {why.ours && why.theirs && <span aria-label="일치">↔</span>}
            {why.theirs && <span style={{ color: color.text }}>{why.theirs}</span>}
          </small>
        )}
        <small style={{ marginLeft: "auto", color: t.fg, whiteSpace: "nowrap" }}>{sure ? TEXT.sure : TEXT.review}</small>
      </div>
    </div>
  );
}
