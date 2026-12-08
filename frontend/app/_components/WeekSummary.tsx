// 이번 주 한눈에 (C-06, 12/6 KHW): 진행 단계만으로는 이번 주에 무엇이 있는지 안 보여서 숫자 칸을 둔다.
// 숫자는 현황 API(counts)에서만 읽는다. 누르면 그 내용을 보는 화면으로 간다.
// 바로 위 페이지 제목 "이번 주 현황"과 겹쳐서 카드 제목은 화면에 쓰지 않는다(읽기 프로그램용 aria-label만, 12/6 KHW).
import Link from "next/link";
import { color } from "../../components/ui/tokens";
import type { RunCounts } from "../../lib/types/core";

const TEXT = {
  title: "이번 주 한눈에",
  unit: { item: "건", customer: "곳", mail: "통" },
  approved: (n: number, total: number) => `승인 ${n}/${total}`,
  noMail: "아직 없음",
  lawLabel: "법령 개정",
  reannounce: (n: number) => `재안내 후보 ${n}건`,
};

interface Tile {
  key: string;
  label: string;
  value: number;
  unit: string;
  href: string;
  sub?: string;
}

function tiles(c: RunCounts): Tile[] {
  // 서버가 옛 응답(새 숫자 칸 없음)을 주면 0으로 본다
  const n = (v: number | undefined) => v ?? 0;
  const done = c.approved + c.sent;
  return [
    { key: "unfit", label: "부적합", value: n(c.unfit), unit: TEXT.unit.item, href: "/collect/" },
    { key: "inspection", label: "통관단계 검사지시", value: n(c.inspection), unit: TEXT.unit.item, href: "/collect/" },
    {
      // 12/8 KHW: 기간 밖(지난 개정)까지 세면 자료 선별의 '이번 주 0건'과 어긋나 나눠 보인다.
      // 재안내 허용 수는 자료 선별 법령 묶음에서 본다 (여기는 후보 수만)
      key: "laws",
      label: TEXT.lawLabel,
      value: n(c.laws_in ?? c.laws),
      unit: TEXT.unit.item,
      href: "/collect/",
      sub: TEXT.reannounce(n(c.laws_out)),
    },
    { key: "customers", label: "관련 고객사", value: n(c.customers), unit: TEXT.unit.customer, href: "/collect/" },
    {
      key: "mails",
      label: "메일",
      value: c.drafts,
      unit: TEXT.unit.mail,
      href: "/drafts/?step=draft",
      sub: c.drafts ? TEXT.approved(done, c.drafts) : TEXT.noMail,
    },
  ];
}

export function WeekSummary({ counts }: { counts: RunCounts }) {
  return (
    <section className="white-card" aria-label={TEXT.title} style={{ marginBottom: 20, padding: "18px 24px" }}>
      <ul style={{ display: "flex", flexWrap: "wrap", gap: 12, listStyle: "none", margin: 0, padding: 0 }}>
        {tiles(counts).map((t) => (
          <li key={t.key} style={{ flex: "1 1 140px", display: "flex" }}>
            <Link
              href={t.href}
              style={{ display: "block", flex: 1, boxSizing: "border-box", padding: "12px 14px", borderRadius: 14, background: color.frame, color: color.text, textDecoration: "none" }}
            >
              <span style={{ display: "block", fontSize: 13, color: color.muted }}>{t.label}</span>
              <span style={{ fontSize: 24, fontWeight: 800, color: t.value ? color.text : color.muted }}>
                {t.value}
                <span style={{ fontSize: 14, fontWeight: 600, marginLeft: 2 }}>{t.unit}</span>
              </span>
              {t.sub && <span style={{ display: "block", fontSize: 12, color: color.muted }}>{t.sub}</span>}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
