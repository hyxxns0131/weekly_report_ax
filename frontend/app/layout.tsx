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
import { groupOfPath, stepOfLocation } from "../components/ui/steps";
import { color } from "../components/ui/tokens";
import "./globals.css";
import { getToken } from "../lib/api/client";
import { getMe, logout } from "../lib/api/core";
import type { Run, StepGroup } from "../lib/types/core";

const TEXT = {
  title: "수입식품 주간 검역 보고서",
  logout: "로그아웃",
  checking: "로그인 확인 중…",
  today: "오늘",
  navOpen: "메뉴 열기",
  navClose: "메뉴 닫기",
  menu: "메뉴",
  noRun: "이번 주 실행 없음",
  weekPick: "보고 주차 고르기",
  latest: "최신",
  open: "마감 전",
  closed: "마감됨",
};

const MENU: { href: string; label: string; owner: string; group: StepGroup | "home" }[] = [
  { href: "/", label: "이번 주 현황", owner: "KHS", group: "home" },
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

function day(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  const dow = DAYS[new Date(y, m - 1, d).getDay()];
  return `${m}/${d}(${dow})`;
}

/** 오늘 날짜 "12/7(월)". 주차는 맨 위 "보고 주차" 하나만 보여 준다 (월~목은 지난주를 보고해 두 주차가 달라 헷갈림, 12/5) */
function today(): string {
  const d = new Date();
  return `${d.getMonth() + 1}/${d.getDate()}(${DAYS[d.getDay()]})`;
}

/** 드롭다운 한 줄: "12월 1주차 · 11/30(월) ~ 12/6(일)" (+ 최신·마감됨) */
function weekOption(run: Run, latest: boolean): string {
  const label = run.week_label.replace(/^\d{4}년 /, "");
  const tags = [latest ? TEXT.latest : null, run.closed_at ? TEXT.closed : null].filter(Boolean);
  const tail = tags.length ? ` (${tags.join(" · ")})` : "";
  return `${label} · ${day(run.period_start)} ~ ${day(run.period_end)}${tail}`;
}

/** 사이드바 배지: 자료 선별·고객사 매칭 "검토 n", 보고서·메일 "승인 대기 n". 0이면 숨긴다 */
function useBadges(): Record<StepGroup, string | null> {
  const { state } = useRunStatus();
  if (state.kind !== "ok") return { b1: null, b2: null };
  const c = state.status.counts;
  return {
    b1: c.review_needed > 0 ? `검토 ${c.review_needed}` : null,
    b2: c.approval_waiting > 0 ? `승인 대기 ${c.approval_waiting}` : null,
  };
}

function Sidebar({ pathname, user, onLogout }: { pathname: string; user: string; onLogout: () => void }) {
  const badges = useBadges();
  const activeGroup = groupOfPath(pathname);
  return (
    <nav className="app-nav" style={{ background: color.sidebar }}>
      <div className="nav-title">{TEXT.title}</div>
      <div className="nav-label">{TEXT.menu}</div>
      {MENU.map((m) => {
        const active = m.group === "home" ? pathname === "/" : activeGroup === m.group;
        const badge = m.group === "home" ? null : badges[m.group];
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

/** 맨 왼쪽 파란 둥근 띠: 프로그램 표시, 메뉴 열기·닫기(☰), 로그인한 사용자 첫 글자 */
function Rail({ user, navOpen, onToggleNav }: { user: string; navOpen: boolean; onToggleNav: () => void }) {
  return (
    <div className="app-rail">
      <span className="rail-logo" aria-hidden title={TEXT.title}>
        검
      </span>
      <button
        type="button"
        onClick={onToggleNav}
        aria-label={navOpen ? TEXT.navClose : TEXT.navOpen}
        aria-expanded={navOpen}
        title={navOpen ? TEXT.navClose : TEXT.navOpen}
      >
        <span aria-hidden>☰</span>
      </button>
      <span className="rail-user" aria-hidden title={user}>
        {user.slice(0, 1)}
      </span>
    </div>
  );
}

function TopBar({ refreshKey, navOpen }: { refreshKey: string; navOpen: boolean }) {
  // 맨 위 줄: 보고 주차(흰 둥근 칸), 오늘 날짜, 오른쪽 실행 기준·알림 종. 메뉴를 닫으면 프로그램 이름도 보인다
  // 12/7 KHW: 보고 주차는 드롭다운. 지난 주차를 고르면 모든 화면이 그 주차로 바뀐다 (기본은 최신 주차)
  const { state, runs, select } = useRunStatus();
  const run = state.kind === "ok" ? state.status.run : null;
  return (
    <header className="app-top">
      {!navOpen && <div style={{ fontSize: 17, fontWeight: 800, marginRight: 8, whiteSpace: "nowrap" }}>{TEXT.title}</div>}
      <div className="top-pill">
        {run ? (
          <>
            <span className="top-muted">보고 주차 </span>
            <select
              aria-label={TEXT.weekPick}
              value={run.id}
              onChange={(e) => {
                const id = Number(e.target.value);
                select(id === runs[0]?.id ? null : id);
              }}
              style={{ border: "none", background: "transparent", font: "inherit", fontWeight: 700, color: "inherit", cursor: "pointer" }}
            >
              {runs.map((r, i) => (
                <option key={r.id} value={r.id}>
                  {weekOption(r, i === 0)}
                </option>
              ))}
            </select>
          </>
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

/** 경로와 ?step=으로 지금 단계를 찾아 단계 바를 띄운다. useSearchParams라서 Suspense 안에 둔다 */
function PageStepBar({ pathname }: { pathname: string }) {
  const params = useSearchParams();
  const loc = stepOfLocation(pathname, params.get("step"));
  if (!loc) return null;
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
  // 사이드바 열기·닫기. 마지막 상태를 브라우저에 기억한다 (서버 기능 없음)
  const [navOpen, setNavOpen] = useState(true);
  useEffect(() => {
    if (localStorage.getItem(NAV_KEY) === "closed") setNavOpen(false);
  }, []);
  function toggleNav() {
    setNavOpen((v) => {
      localStorage.setItem(NAV_KEY, v ? "closed" : "open");
      return !v;
    });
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
              <Rail user={user} navOpen={navOpen} onToggleNav={toggleNav} />
              {navOpen && <Sidebar pathname={pathname} user={user} onLogout={onLogout} />}
              <div className={`app-main${pathname === "/" ? " home" : ""}`}>
                <TopBar refreshKey={refreshKey} navOpen={navOpen} />
                <main className="app-body" style={{ minWidth: 0 }}>
                  <div style={{ padding: "12px 36px 36px 30px", maxWidth: 1400 }}>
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
