// 12/11 HS 시안: 칸마다 위에 색 띠(0이면 회색)와 어디서 온 숫자인지(출처) 작은 글자.
// 12/10 홈 UI(LSY 임시): 2×2 숫자 칸 + 제목 옆 '검토 필요 N건' 배지. 메일 숫자는 오늘 할 일 카드로 옮김.
// 이번 주 한눈에 (C-06, 12/6 KHW): 진행 단계만으로는 이번 주에 무엇이 있는지 안 보여서 숫자 칸을 둔다.
// 숫자는 현황 API(counts)에서만 읽는다. 누르면 그 내용을 보는 화면으로 간다.
// 바로 위 페이지 제목 "이번 주 현황"과 겹쳐서 카드 제목은 화면에 쓰지 않는다(읽기 프로그램용 aria-label만, 12/6 KHW).
// 법령 숫자만은 자료 선별 화면과 같은 목록(b1 GET /law, 무관·옛 행을 뺀 것)을 읽어 센다 (12/10 KHW:
// 현황 counts는 법령 표 전체를 세서 무관으로 뺀 공지까지 들어가 '최신 법령 1건'과 어긋났다).
import Link from "next/link";
import { useEffect, useState } from "react";
import { color } from "../../components/ui/tokens";
import { getLaw } from "../../lib/api/b1/law";
import type { LawChange, Run, RunCounts } from "../../lib/types/core";

const TEXT = {
  title: "이번 주 한눈에",
  heading: "자료 선별·고객사 매칭",
  review: (n: number) => `검토 필요 ${n}건`,
  reviewNone: "검토 필요 없음",
  // 12/12 KHW: 수집 실패(법제처 포함)가 있으면 배지로 알린다. 실패로 0건인 칸이 '이번 주 없음'처럼 보이지 않게
  failed: (n: number) => `수집 실패 ${n}곳`,
  failedHint: "어느 출처가 왜 실패했는지 자료 선별 화면 위쪽 경고에서 볼 수 있어요",
  unit: { item: "건", customer: "곳" },
  lawLabel: "법령 개정",
  reannounce: (n: number) => `재안내 후보 ${n}건`,
  src: { unfit: "정보마루", inspection: "정보마루", laws: "법제처·식약처", customers: "매칭 결과" },
};

interface Tile {
  key: string;
  label: string;
  value: number;
  unit: string;
  href: string;
  src: string;
  sub?: string;
}

interface LawTally {
  inside: number;
  out: number;
}

/** 이번 주 새 법령인가: 공포·고시일 기준, 없으면 시행일, 둘 다 없으면 이번 주 (b1 result.in_period와 같은 규칙). */
function lawInPeriod(law: LawChange, run: Run): boolean {
  const d = law.promulgated_at ?? law.effective_at;
  if (d === null || !run.period_start || !run.period_end) return true;
  return run.period_start.slice(0, 10) <= d && d <= run.period_end.slice(0, 10);
}

function tiles(c: RunCounts, laws: LawTally | null): Tile[] {
  // 서버가 옛 응답(새 숫자 칸 없음)을 주면 0으로 본다
  const n = (v: number | undefined) => v ?? 0;
  return [
    { key: "unfit", label: "부적합", value: n(c.unfit), unit: TEXT.unit.item, href: "/collect/", src: TEXT.src.unfit },
    { key: "inspection", label: "통관단계 검사지시", value: n(c.inspection), unit: TEXT.unit.item, href: "/collect/", src: TEXT.src.inspection },
    {
      // 12/8 KHW: 기간 밖(지난 개정)까지 세면 자료 선별의 '이번 주 0건'과 어긋나 나눠 보인다.
      // 재안내 허용 수는 자료 선별 법령 묶음에서 본다 (여기는 후보 수만)
      key: "laws",
      label: TEXT.lawLabel,
      value: laws ? laws.inside : n(c.laws_in ?? c.laws),
      unit: TEXT.unit.item,
      href: "/collect/",
      src: TEXT.src.laws,
      sub: TEXT.reannounce(laws ? laws.out : n(c.laws_out)),
    },
    { key: "customers", label: "관련 고객사", value: n(c.customers), unit: TEXT.unit.customer, href: "/collect/", src: TEXT.src.customers },
  ];
}

export function WeekSummary({ counts, run }: { counts: RunCounts; run: Run }) {
  const [laws, setLaws] = useState<LawTally | null>(null); // null = 못 읽음 → 현황 숫자를 쓴다
  useEffect(() => {
    let alive = true;
    getLaw(run.id)
      .then((list) => {
        if (!alive) return;
        const inside = list.filter((l) => lawInPeriod(l, run)).length;
        setLaws({ inside, out: list.length - inside });
      })
      .catch(() => alive && setLaws(null));
    return () => {
      alive = false;
    };
  }, [run]);
  return (
    <section aria-label={TEXT.title} className="white-card home-cell" style={{ display: "flex", flexDirection: "column", padding: "16px 20px", minWidth: 0 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
        <h2 style={{ margin: 0, fontSize: 17, fontWeight: 700 }}>
          <Link href="/collect/" style={{ color: color.text, textDecoration: "none" }}>
            {TEXT.heading} ›
          </Link>
        </h2>
        {counts.collect_failed > 0 && (
          <Link
            href="/collect/"
            title={TEXT.failedHint}
            style={{
              marginLeft: "auto",
              fontSize: 15,
              fontWeight: 700,
              padding: "5px 12px",
              borderRadius: 8,
              color: color.danger,
              background: "#fdecec",
              textDecoration: "none",
            }}
          >
            ✖ {TEXT.failed(counts.collect_failed)}
          </Link>
        )}
        <span
          style={{
            marginLeft: counts.collect_failed > 0 ? 0 : "auto",
            fontSize: 15,
            fontWeight: 700,
            padding: "5px 12px",
            borderRadius: 8,
            color: counts.review_needed ? color.warning : color.muted,
            background: counts.review_needed ? "#fdf6ec" : "#f6f8fb",
          }}
        >
          {counts.review_needed ? TEXT.review(counts.review_needed) : TEXT.reviewNone}
        </span>
      </div>
      <ul style={{ flex: 1, display: "grid", gridTemplateColumns: "1fr 1fr", gridAutoRows: "minmax(52px, 1fr)", gap: 10, listStyle: "none", margin: 0, padding: 0 }}>
        {tiles(counts, laws).map((t) => (
          <li key={t.key} style={{ display: "flex" }}>
            <Link href={t.href} className={`tile stat-tile stat-${t.key}${t.value ? "" : " zero"}`}>
              <span className="stat-head">
                <span style={{ fontSize: "clamp(14px, 2vh, 17px)" }}>{t.label}</span>
                <span className="stat-src">{t.src}</span>
              </span>
              <span className="stat-num" style={{ fontSize: "clamp(24px, 4vh, 36px)", lineHeight: 1, fontWeight: 800 }}>
                {t.value}
                <span style={{ fontSize: "clamp(13px, 2vh, 17px)", fontWeight: 600, marginLeft: 3 }}>{t.unit}</span>
              </span>
              {t.sub && <span className="tile-sub" style={{ display: "block", fontSize: 12, color: color.muted }}>{t.sub}</span>}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
