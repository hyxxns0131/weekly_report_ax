"use client";
// 🏢 고객사 관리 팝업의 검색 + 페이지 나누기 (LSH, B1-15 · 12-09 기업 피드백).
// 고객사가 수십 곳이 되면 찾기 어렵다 → 이름·키워드·제조사로 검색, 검색칸이 비면 5곳씩 페이지로 본다.
import { useEffect, useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import type { CustomerDomain, CustomerSetting } from "../../../lib/types/b1";

export const PAGE_SIZE = 5;

const TEXT = {
  placeholder: "고객사 이름·키워드·제조사로 찾기",
  clear: "지우기",
  found: (n: number) => `검색 결과 ${n}곳`,
  range: (a: number, b: number, n: number) => `${a}~${b} / 전체 ${n}곳`,
  none: "찾는 고객사가 없습니다",
  prev: "이전 쪽",
  next: "다음 쪽",
};

// 분야 이름 (ManualCustomers DOMAINS와 같은 글자). "식품"·"용기"로 찾을 수 있게 검색에 넣는다
const DOMAIN_WORDS: Record<CustomerDomain, string> = {
  food: "식품(가공식품)",
  agri: "농·임·수·축산물 식품",
  additive: "식품첨가물",
  container: "기구·용기·포장",
};

const norm = (s: string | null | undefined) => (s ?? "").replace(/[\s·ㆍ.]+/g, "").toLowerCase();

/** 이름·설명(예: "(…) 용기 회사")·분야·키워드(식품유형·원산지·상위 품목)·등록 키워드·제조사·HS 코드 중
 *  하나라도 검색어를 품으면 맞다. 설명은 화면 검색에만 쓴다 (밖으로 보내지 않음). */
export function matchCustomer(c: CustomerSetting, query: string): boolean {
  const q = norm(query);
  if (!q) return true;
  const hay = [
    c.display_name,
    c.customer_id,
    c.persona,
    c.domain ? DOMAIN_WORDS[c.domain] : "",
    c.products,
    ...c.food_types,
    ...c.words,
    ...c.makers,
    ...c.hs_codes,
    ...c.keywords.flatMap((k) => [k.food_type, k.origin_country, k.group]),
  ];
  return hay.some((h) => norm(h).includes(q));
}

export function SearchBox({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <div style={{ display: "flex", gap: space.xs, alignItems: "center", marginBottom: space.sm }}>
      <span aria-hidden>🔍</span>
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={TEXT.placeholder}
        aria-label={TEXT.placeholder}
        style={{ flex: 1, minWidth: 0 }}
      />
      {value && (
        <button type="button" onClick={() => onChange("")} style={{ fontSize: 12 }}>
          {TEXT.clear}
        </button>
      )}
    </div>
  );
}

/** 검색어로 거르고, 검색칸이 비어 있으면 5곳씩 나눈다. 검색 중에는 맞는 것을 모두 보인다. */
export function usePaged<T extends CustomerSetting>(rows: T[], query: string): { shown: T[]; pager: React.ReactNode } {
  const [page, setPage] = useState(0);
  const hits = rows.filter((r) => matchCustomer(r, query));
  const searching = query.trim() !== "";
  const pages = Math.max(1, Math.ceil(hits.length / PAGE_SIZE));
  const now = Math.min(page, pages - 1);
  useEffect(() => setPage(0), [query]); // 검색어가 바뀌면 첫 쪽으로
  const shown = searching ? hits : hits.slice(now * PAGE_SIZE, now * PAGE_SIZE + PAGE_SIZE);

  let pager: React.ReactNode;
  if (searching) {
    pager = <Note>{hits.length ? TEXT.found(hits.length) : TEXT.none}</Note>;
  } else if (hits.length > PAGE_SIZE) {
    pager = (
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 2, marginTop: space.sm }}>
        <div style={{ display: "flex", gap: space.xs, alignItems: "center", flexWrap: "wrap", justifyContent: "center" }}>
          <button type="button" aria-label={TEXT.prev} disabled={now === 0} onClick={() => setPage(now - 1)} style={{ fontSize: 12 }}>
            ◀
          </button>
          {Array.from({ length: pages }, (_, i) => (
            <button
              key={i}
              type="button"
              aria-current={i === now ? "page" : undefined}
              onClick={() => setPage(i)}
              style={{ fontSize: 12, minWidth: 28, fontWeight: i === now ? 700 : 400, color: i === now ? color.primary : undefined }}
            >
              {i + 1}
            </button>
          ))}
          <button type="button" aria-label={TEXT.next} disabled={now === pages - 1} onClick={() => setPage(now + 1)} style={{ fontSize: 12 }}>
            ▶
          </button>
        </div>
        <Note>{TEXT.range(now * PAGE_SIZE + 1, Math.min((now + 1) * PAGE_SIZE, hits.length), hits.length)}</Note>
      </div>
    );
  } else {
    pager = null;
  }
  return { shown, pager };
}

function Note({ children }: { children: React.ReactNode }) {
  return <small style={{ display: "block", textAlign: "center", color: color.muted, marginTop: space.xs }}>{children}</small>;
}
