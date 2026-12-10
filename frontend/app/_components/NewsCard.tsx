"use client";
// 이번 주 알림 (C-06 홈 UI, 12/10). 알림 종과 같은 목록(GET /core/runs/{id}/notices)을 같은 순서로 보여 준다.
// 제목을 누르면 원문(url)이 새 창으로 열린다. 카드에 들어가는 만큼만 보이고 나머지는 "더 보기 (N건)".
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { color } from "../../components/ui/tokens";
import { getNotices } from "../../lib/api/core";
import type { Notice } from "../../lib/types/core";

const TEXT = {
  title: (n: number) => `이번 주 알림 ${n}건`,
  none: "이번 주 알림이 없어요.",
  more: (n: number) => `더 보기 (${n}건)`,
  less: "접기",
  kind: { law_change: "법령 개정", inspection_order: "통관단계 검사지시" },
  failed: "알림을 불러오지 못했어요",
};

export function NewsCard({ runId }: { runId: number }) {
  const [items, setItems] = useState<Notice[] | null>(null);
  const [error, setError] = useState(false);
  const [fit, setFit] = useState<number>(Infinity);
  const [all, setAll] = useState(false);
  const listRef = useRef<HTMLUListElement>(null);

  useEffect(() => {
    let alive = true;
    getNotices(runId)
      .then((r) => alive && setItems(r.items))
      .catch(() => alive && setError(true));
    return () => {
      alive = false;
    };
  }, [runId]);

  // 화면 아래 끝까지 들어가는 줄 수를 센다 (창 크기가 바뀌면 다시)
  const measure = useCallback(() => {
    const ul = listRef.current;
    if (!ul) return;
    const limit = window.innerHeight - 70; // 아래 여백 + [더 보기] 자리
    const rows = Array.from(ul.children) as HTMLElement[];
    let n = 0;
    for (const r of rows) {
      if (r.getBoundingClientRect().bottom + window.scrollY > limit) break;
      n += 1;
    }
    setFit(Math.max(3, n));
  }, []);
  useLayoutEffect(() => {
    setFit(Infinity);
  }, [items]);
  useLayoutEffect(() => {
    if (fit === Infinity) measure();
  }, [fit, measure]);
  useEffect(() => {
    const on = () => setFit(Infinity);
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);

  const list = items ?? [];
  const shown = all ? list : list.slice(0, fit);
  const hidden = list.length - shown.length;

  return (
    <section className="white-card" aria-label="이번 주 알림" style={{ flex: "1 1 380px", padding: "24px 30px", minWidth: 0 }}>
      <h2 style={{ margin: "0 0 6px", fontSize: 17, fontWeight: 700 }}>{TEXT.title(list.length)}</h2>
      {error && <p style={{ color: color.danger, margin: 0 }}>{TEXT.failed}</p>}
      {items && list.length === 0 && <p style={{ color: color.muted, margin: 0 }}>{TEXT.none}</p>}
      <ul ref={listRef} style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {shown.map((n, i) => (
          <li key={n.id} className="news-row" style={{ display: "flex", alignItems: "center", gap: 14, padding: "14px 0", minWidth: 0, borderTop: i ? `1px solid ${color.border}` : "none" }}>
            <span style={{ fontSize: 12, fontWeight: 700, color: "#0a4179", background: "#e6f1fc", padding: "3px 9px", borderRadius: 6, whiteSpace: "nowrap" }}>
              {TEXT.kind[n.kind]}
            </span>
            {n.url ? (
              <a href={n.url} target="_blank" rel="noreferrer" className="news-link news-title" style={{ color: "#1b2a3d", fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                {n.title} <span aria-hidden style={{ color: color.muted, fontSize: 12 }}>↗</span>
              </a>
            ) : (
              <span className="news-title" style={{ fontWeight: 600 }}>{n.title}</span>
            )}
          </li>
        ))}
      </ul>
      {(hidden > 0 || all) && list.length > 3 && (
        <button type="button" onClick={() => setAll(!all)} style={{ marginTop: 8, background: "none", border: "none", padding: 0, color: "#0a4179", fontWeight: 700, cursor: "pointer" }}>
          {all ? TEXT.less : TEXT.more(hidden)}
        </button>
      )}
      <style>{`.news-link{text-decoration:none}.news-link:hover{text-decoration:underline}`}</style>
    </section>
  );
}
