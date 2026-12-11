"use client";
// 사이드바(역할 3개 + 설정)·맨 위 줄·알림 종·단계 바와 로그인 확인 (KHS 고정 파일, DESIGN.md 1-0·3-2).
// 바꿀 일이 있으면 PR "변경 요청"에 적는다.
// 화면 쪽 확인: 토큰이 없거나 /api/core/auth/me가 실패하면 /login으로 보낸다.
// 실제 차단은 FastAPI(require_login)가 한다 (AGENTS.md 0-6-1).

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { type ReactNode, Suspense, useEffect, useState } from "react";
import { NoticeBell } from "../components/ui/NoticeBell";
import { RunStatusProvider, useRunStatus } from "../components/ui/RunStatusContext";
import { StepBar } from "../components/ui/StepBar";
import { WeekPicker } from "../components/ui/WeekPicker";
import { groupOfPath, stepOfLocation, stepsOf } from "../components/ui/steps";
import { color } from "../components/ui/tokens";
import "./globals.css";
import { getToken } from "../lib/api/client";
import { getMe, logout } from "../lib/api/core";
import type { StepGroup } from "../lib/types/core";

const TEXT = {
  title: "수입식품 주간 검역 보고서",
  logout: "로그아웃",
  checking: "로그인 확인 중…",
  today: "오늘",
  company: "관세법인 에스에이엠씨",
  navOpen: "메뉴 열기",
  navClose: "메뉴 접기",
  home: "이번 주 현황",
  range: "수집 범위",
  sendAt: "안내 발송 예정",
  noRun: "이번 주 실행 없음",
  open: "마감 전",
  closed: "마감됨",
};

// group "page": 단계 바·배지 없이 주소로만 켜지는 탭 (12/10 KHS "보고서 자동 생성")
const MENU: { href: string; label: string; owner: string; group: StepGroup | "home" | "page" }[] = [
  { href: "/", label: "이번 주 현황", owner: "KHS", group: "home" },
  { href: "/auto-report/", label: "보고서 자동 생성", owner: "KHS", group: "page" },
  { href: "/collect/", label: "자료 선별·고객사 매칭", owner: "LSH", group: "b1" },
  { href: "/drafts/", label: "보고서·메일", owner: "KHW", group: "b2" },
];

const BOTTOM: { href: string; label: string }[] = [
  { href: "/settings/", label: "설정" },
  { href: "/connections/", label: "연결 설정" },
];

const NAV_KEY = "weekly.nav";

const DAYS = ["일", "월", "화", "수", "목", "금", "토"];

function normalize(path: string): string {
  return path.endsWith("/") ? path : `${path}/`;
}

/** 오늘 날짜 "12/7(월)". 주차는 맨 위 "보고 주차" 하나만 보여 준다 (월~목은 지난주를 보고해 두 주차가 달라 헷갈림, 12/5) */
function today(): string {
  const d = new Date();
  return `${d.getMonth() + 1}/${d.getDate()}(${DAYS[d.getDay()]})`;
}

/** 사이드바 배지: 자료 선별·고객사 매칭 "검토 n", 보고서·메일 "승인 대기 n". 0이면 숨긴다 */
function useBadges(): Record<StepGroup, string | null> {
  const { state } = useRunStatus();
  if (state.kind !== "ok") return { b1: null, b2: null };
  const c = state.status.counts;
  return {
    b1: null, // 12/10 홈 UI: 검토 필요는 홈 숫자 칸 배지에서 보여 주므로 메뉴에서는 뺐다 (시안)
    b2: c.approval_waiting > 0 ? `승인 대기 ${c.approval_waiting}` : null,
  };
}

function Sidebar({ pathname, user, onLogout, onCollapse }: { pathname: string; user: string; onLogout: () => void; onCollapse: () => void }) {
  const badges = useBadges();
  const activeGroup = groupOfPath(pathname);
  return (
    <nav className="app-nav" style={{ background: color.sidebar }}>
      {/* 12/10 홈 UI(LSY 임시, 사용자 허락): 회사 로고 */}
      <button type="button" className="nav-collapse" onClick={onCollapse} aria-label={TEXT.navClose} title={TEXT.navClose}>
        «
      </button>
      <div className="nav-logo" role="img" aria-label={TEXT.title}>
        <img src="/samc_mark.png" alt="" />
        {/* 회사 이름은 그림이 아니라 글자로 써서 작게 줄여도 흐리지 않게 */}
        <span>{TEXT.company}</span>
      </div>
      {/* 12/11 HS 시안: 로고 아래 항공우편 줄무늬 (꾸밈) */}
      <div className="nav-air" aria-hidden />
      {MENU.map((m) => {
        const active =
          m.group === "home"
            ? pathname === "/"
            : m.group === "page"
              ? normalize(pathname) === m.href
              : activeGroup === m.group;
        const badge = m.group === "home" || m.group === "page" ? null : badges[m.group];
        return (
          <Link key={m.href} href={m.href} className={active ? "active" : undefined} aria-current={active ? "page" : undefined}>
            <span style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "2px 6px" }}>
              <span style={{ whiteSpace: "nowrap" }}>{m.label}</span>
              {/* 담당자 이름(· KHS 등)은 사용자 화면에 보이지 않게 뺐다 (2026-12-02, KHS 허락). owner 값은 코드 안내용으로만 둔다 */}
              {badge && <span className="nav-badge">{badge}</span>}
            </span>
          </Link>
        );
      })}
      <div className="nav-bottom">
        <div style={{ display: "flex", gap: 4 }}>
          {BOTTOM.map((b) => (
            <Link key={b.href} href={b.href} className={`small${pathname === b.href ? " active" : ""}`}>
              {b.label}
            </Link>
          ))}
        </div>
        <div className="nav-user">
          <span>👤 {user}</span>
          <button type="button" onClick={onLogout}>
            {TEXT.logout}
          </button>
        </div>
      </div>
    </nav>
  );
}

function TopBar({ refreshKey }: { refreshKey: string }) {
  // 맨 위 줄: 보고 주차(흰 둥근 칸), 오늘 날짜, 오른쪽 실행 기준·알림 종. 메뉴를 닫으면 프로그램 이름도 보인다
  // 12/7 KHW: 보고 주차는 드롭다운. 지난 주차를 고르면 모든 화면이 그 주차로 바뀐다 (기본은 최신 주차)
  const { state } = useRunStatus();
  const run = state.kind === "ok" ? state.status.run : null;
  return (
    <header className="app-top">
      <div className="top-pill">
        {run ? (
          <WeekPicker run={run} />
        ) : (
          <span className="top-muted">{state.kind === "loading" ? "" : TEXT.noRun}</span>
        )}
      </div>
      <div className="top-now">
        <span className="top-muted">{TEXT.today} </span>
        {today()}
      </div>
      <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 12 }}>
        {run && <span className="top-rule">{run.closed_at ? TEXT.closed : TEXT.open}</span>}
        <NoticeBell runId={run?.id ?? null} refreshKey={refreshKey} />
      </div>
    </header>
  );
}

/** 접힌 사이드바 아이콘 (선 아이콘, 글자색을 따른다) */
const ICON_PATHS: Record<string, string[]> = {
  "/": ["M3 10.5 12 3l9 7.5", "M5 9.5V21h14V9.5", "M9.5 21v-6h5v6"],
  "/auto-report/": ["M6 3h9l4 4v14H6z", "M14 3v5h5", "M9 13h7", "M9 17h5"],
  "/collect/": ["M10.5 18a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15z", "m21 21-5.2-5.2"],
  "/drafts/": ["M3 6h18v12H3z", "m3 7 9 6 9-6"],
  "/settings/": ["M4 7h10", "M18 7h2", "M4 17h4", "M12 17h8", "M16 5v4", "M10 15v4"],
  "/connections/": ["M9 15 15 9", "M10.5 6.5 12 5a4.2 4.2 0 0 1 6 6l-1.5 1.5", "M13.5 17.5 12 19a4.2 4.2 0 0 1-6-6l1.5-1.5"],
};

function NavIcon({ href }: { href: string }) {
  return (
    <svg aria-hidden width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
      {(ICON_PATHS[href] ?? []).map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}

/** "2026-12-11" → "12/11(금)" */
function md(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${m}/${d}(${DAYS[new Date(y, m - 1, d).getDay()]})`;
}

/** 마감일 다음 월요일 (메일이 도착하는 날, AGENTS.md 3장: 월요일 오전 8시) */
function nextMonday(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  const t = new Date(y, m - 1, d);
  do t.setDate(t.getDate() + 1);
  while (t.getDay() !== 1);
  return `${t.getMonth() + 1}/${t.getDate()}(월)`;
}

/** 홈만: 남색 띠 안의 둘째 줄(오늘·수집 범위·발송 예정)과 제목 (12/10 홈 UI) */
function HomeBandMeta() {
  const { state } = useRunStatus();
  const run = state.kind === "ok" ? state.status.run : null;
  return (
    <div className="band-meta">
      <div className="band-line">
        <span>
          {TEXT.today} <b>{today()}</b>
        </span>
        {run && (
          <>
            <span>
              {TEXT.range} · <b>{md(run.period_start)} ~ {md(run.period_end)}</b>
            </span>
            <span>
              {TEXT.sendAt} · <b>{nextMonday(run.shown_end)} 08:00</b>
            </span>
          </>
        )}
      </div>
      <h1>{TEXT.home}</h1>
    </div>
  );
}

/** 홈 남색 띠 오른쪽 꾸밈 (12/11 HS 시안): 점 격자 + 선 지구본 + 세계에서 한 곳으로 모이는 항로. 글자를 가리지 않게 오른쪽에만 */
function HomeBandFx() {
  return (
    <svg className="band-fx" viewBox="0 0 1300 150" preserveAspectRatio="xMaxYMid slice" aria-hidden>
      <defs>
        <linearGradient id="bandFade" x1="0" x2="1">
          <stop offset="0" stopColor="#fff" stopOpacity="0" />
          <stop offset=".55" stopColor="#fff" stopOpacity=".10" />
          <stop offset="1" stopColor="#fff" stopOpacity=".22" />
        </linearGradient>
        <radialGradient id="bandGlow">
          <stop offset="0" stopColor="#9fd0ff" stopOpacity=".9" />
          <stop offset="1" stopColor="#9fd0ff" stopOpacity="0" />
        </radialGradient>
        <pattern id="bandDots" width="12" height="12" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1.1" fill="#fff" />
        </pattern>
        <filter id="bandBlur" x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur stdDeviation="1.2" />
        </filter>
        <mask id="bandMask">
          <rect width="1300" height="150" fill="url(#bandFade)" />
        </mask>
      </defs>
      <rect width="1300" height="150" fill="url(#bandDots)" mask="url(#bandMask)" />
      <g fill="none" stroke="#bfe0ff" strokeOpacity=".28" strokeWidth="1">
        <ellipse cx="1120" cy="75" rx="150" ry="150" />
        <ellipse cx="1120" cy="75" rx="95" ry="150" />
        <ellipse cx="1120" cy="75" rx="40" ry="150" />
        <path d="M970 30 H1270 M970 75 H1270 M970 120 H1270" />
      </g>
      {/* 항로 4개는 모두 바깥 → 가운데(한국 쪽 빛나는 점)로 그린다. 그 위로 빛 줄기가 계속 흘러 들어온다 (12/11 HS) */}
      <g fill="none" stroke="#7fc1ff" strokeWidth="1.6" strokeLinecap="round" strokeDasharray="2 6">
        <path className="fx-route" d="M640 120 Q 840 -10 1060 62" strokeOpacity=".75" />
        <path className="fx-route" d="M760 140 Q 930 40 1060 62" strokeOpacity=".6" />
        <path className="fx-route" d="M1250 40 Q 1150 0 1060 62" strokeOpacity=".6" />
        <path className="fx-route" d="M1260 110 Q 1170 120 1060 62" strokeOpacity=".5" />
      </g>
      <g fill="none" stroke="#e6f4ff" strokeWidth="2.6" strokeLinecap="round" filter="url(#bandBlur)">
        <path className="fx-beam" pathLength={100} d="M640 120 Q 840 -10 1060 62" />
        <path className="fx-beam b2" pathLength={100} d="M760 140 Q 930 40 1060 62" />
        <path className="fx-beam b3" pathLength={100} d="M1250 40 Q 1150 0 1060 62" />
        <path className="fx-beam b4" pathLength={100} d="M1260 110 Q 1170 120 1060 62" />
      </g>
      <circle className="fx-ring" cx="1060" cy="62" r="8" fill="none" stroke="#bfe0ff" strokeWidth="1.5" />
      <circle className="fx-ring r2" cx="1060" cy="62" r="8" fill="none" stroke="#bfe0ff" strokeWidth="1.5" />
      <circle className="fx-glow hub" cx="1060" cy="62" r="22" fill="url(#bandGlow)" />
      <circle cx="1060" cy="62" r="4" fill="#fff" />
      <g fill="url(#bandGlow)">
        <circle className="fx-glow" cx="640" cy="120" r="10" />
        <circle className="fx-glow d2" cx="760" cy="140" r="10" />
        <circle className="fx-glow d3" cx="1250" cy="40" r="10" />
        <circle className="fx-glow d4" cx="1260" cy="110" r="10" />
      </g>
      <g fill="#cfe7ff">
        <circle className="fx-dot" cx="640" cy="120" r="3" />
        <circle className="fx-dot d2" cx="760" cy="140" r="3" />
        <circle className="fx-dot d3" cx="1250" cy="40" r="3" />
        <circle className="fx-dot d4" cx="1260" cy="110" r="3" />
      </g>
    </svg>
  );
}

/** 경로와 ?step=으로 지금 단계를 찾아 단계 바를 띄운다. useSearchParams라서 Suspense 안에 둔다 */
function PageStepBar({ pathname }: { pathname: string }) {
  const params = useSearchParams();
  const loc = stepOfLocation(pathname, params.get("step"));
  // 12/8 KHW: 단계가 하나뿐인 칸(자료 선별·고객사 매칭)은 단계 바를 그리지 않는다. 화면 하나로 합쳤기 때문.
  if (!loc || stepsOf(loc.group).length < 2) return null;
  return <StepBar group={loc.group} current={loc.key} />;
}

function SearchKey({ onChange }: { onChange: (s: string) => void }) {
  const params = useSearchParams();
  const s = params.toString();
  useEffect(() => onChange(s), [s, onChange]);
  return null;
}

export default function RootLayout({ children }: { children: ReactNode }) {
  const pathname = normalize(usePathname() ?? "/");
  const router = useRouter();
  const isLogin = pathname === "/login/";
  const [user, setUser] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  // 메뉴 접기·펼치기 (12/10 다시 넣음). 마지막 상태를 브라우저에 기억한다 (서버 기능 없음)
  const [navOpen, setNavOpen] = useState(true);
  useEffect(() => {
    try {
      if (localStorage.getItem(NAV_KEY) === "closed") setNavOpen(false);
    } catch {
      // 브라우저 저장소를 못 쓰면 늘 펼친 채로 둔다
    }
  }, []);
  function setNav(open: boolean) {
    setNavOpen(open);
    try {
      localStorage.setItem(NAV_KEY, open ? "open" : "closed");
    } catch {
      // 기억만 못 할 뿐 화면은 바뀐다
    }
  }
  useEffect(() => {
    if (isLogin) return;
    if (!getToken()) {
      router.replace("/login/");
      return;
    }
    getMe()
      .then((me) => setUser(me.username))
      .catch(() => router.replace("/login/"));
  }, [isLogin, pathname, router]);

  async function onLogout() {
    await logout().catch(() => undefined);
    setUser(null);
    router.replace("/login/");
  }

  const refreshKey = `${pathname}?${search}`;

  return (
    <html lang="ko">
      <head>
        <title>{TEXT.title}</title>
      </head>
      <body>
        {isLogin ? (
          children
        ) : user === null ? (
          <p style={{ padding: 24, color: color.muted }}>{TEXT.checking}</p>
        ) : (
          <RunStatusProvider refreshKey={refreshKey}>
            <Suspense fallback={null}>
              <SearchKey onChange={setSearch} />
            </Suspense>
            <div className="app-frame">
              {/* 12/10 홈 UI: 시안대로 맨 왼쪽 파란 띠는 없애고 메뉴를 늘 연다 (로그인 사용자·로그아웃은 메뉴 아래) */}
              {navOpen ? (
                <Sidebar pathname={pathname} user={user} onLogout={onLogout} onCollapse={() => setNav(false)} />
              ) : (
                // 접어도 흰 사이드바 자리는 남기고 글자만 숨긴다 (12/10)
                <nav className="app-nav nav-closed" aria-label={TEXT.navOpen}>
                  <button type="button" className="nav-open" onClick={() => setNav(true)} aria-label={TEXT.navOpen} title={TEXT.navOpen}>
                    ☰
                  </button>
                  {/* 아래쪽 묶음(설정·연결 설정)의 첫 아이콘부터 맨 아래로 내린다 (메뉴 수가 바뀌어도 안전, #159 리뷰) */}
                  {/* 접힌 상태에서도 아이콘으로 각 화면에 바로 간다. 이름은 마우스를 올리면 보인다 */}
                  {[...MENU, ...BOTTOM.map((b) => ({ ...b, owner: "", group: "home" as const }))].map((m, i) => {
                    const active = normalize(m.href) === pathname;
                    return (
                      <Link key={m.href} href={m.href} className={`nav-icon${active ? " active" : ""}${i === MENU.length ? " nav-icon-bottom-first" : ""}`} title={m.label} aria-label={m.label} aria-current={active ? "page" : undefined}>
                        <NavIcon href={m.href} />
                      </Link>
                    );
                  })}
                  {/* 접어도 로그인 사용자와 로그아웃이 보이게 (#159 리뷰 3) */}
                  <span className="nav-user-dot" title={user} aria-label={user}>
                    {user.slice(0, 1).toUpperCase()}
                  </span>
                  <button type="button" className="nav-icon nav-logout" onClick={onLogout} title={TEXT.logout} aria-label={TEXT.logout}>
                    <svg aria-hidden width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
                      <path d="m16 17 5-5-5-5" />
                      <path d="M21 12H9" />
                    </svg>
                  </button>
                </nav>
              )}
              <div className={`app-main${pathname === "/" ? " home" : ""}`}>
                {pathname === "/" ? (
                  <div className="home-band">
                    <HomeBandFx />
                    <TopBar refreshKey={refreshKey} />
                    <HomeBandMeta />
                  </div>
                ) : (
                  <TopBar refreshKey={refreshKey} />
                )}
                <main className="app-body" style={{ minWidth: 0 }}>
                  <div className="body-inner">
                    <Suspense fallback={null}>
                      <PageStepBar pathname={pathname} />
                    </Suspense>
                    {children}
                  </div>
                </main>
              </div>
            </div>
          </RunStatusProvider>
        )}
      </body>
    </html>
  );
}
