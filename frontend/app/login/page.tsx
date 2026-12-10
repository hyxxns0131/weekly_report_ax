"use client";
// 로그인 (C-08). 첫 화면. DESIGN.md 1-2.
// 12/10 SAMC 6번: 구글 계정 로그인이 기본이다. [Google 계정으로 로그인] → 구글 로그인·동의 →
// 서버(/api/core/auth/google/callback)가 이 화면으로 ?google_code=일회용번호 를 붙여 돌려보낸다 → 로그인 표를 받는다.
// 관리자 아이디·비밀번호는 구글을 못 쓸 때(인터넷·구글 설정 문제) 비상용으로 아래에 작게 둔다.

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { color } from "../../components/ui/tokens";
import { ApiError } from "../../lib/api/client";
import { getLoginOptions, googleFinish, googleStart, login } from "../../lib/api/core";
import type { LoginOptions } from "../../lib/types/core";

const TEXT = {
  title: "수입식품 주간 검역 보고서",
  google: "Google 계정으로 로그인",
  googleBusy: "구글로 이동하는 중…",
  googleHelp: "프로그램에 등록한 구글 계정으로 로그인해요. 처음엔 드라이브 읽기·저장, Gmail 임시보관함 저장을 허용해 주세요.",
  finishing: "로그인하는 중…",
  googleOff: "구글 로그인이 아직 설정되지 않았어요 (.env의 GOOGLE_LOGIN_EMAILS). 아래 관리자 로그인을 써 주세요.",
  noLogin: "로그인 방법이 아직 설정되지 않았어요. .env에 GOOGLE_LOGIN_EMAILS(구글 로그인) 또는 ADMIN_USERNAME·ADMIN_PASSWORD(관리자 로그인)를 넣고 백엔드를 다시 켜 주세요.",
  adminToggle: "관리자 로그인 (구글을 쓸 수 없을 때)",
  username: "아이디",
  password: "비밀번호",
  submit: "로그인",
  submitting: "확인 중…",
  failed: "아이디 또는 비밀번호가 맞지 않습니다",
  continue: "계속",
  // 서버 core/auth/google.py ERRORS와 같은 키
  errors: {
    not_allowed: "등록되지 않은 구글 계정이에요. 프로그램에 등록한 구글 계정으로 로그인해 주세요.",
    denied: "구글 로그인을 취소했어요.",
    expired: "로그인 시간이 지났어요. 다시 눌러 주세요.",
    failed: "구글 로그인에 실패했어요. 잠시 뒤 다시 해 주세요.",
  } as Record<string, string>,
};

export default function LoginPage() {
  const router = useRouter();
  const [options, setOptions] = useState<LoginOptions | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [showAdmin, setShowAdmin] = useState(false);

  useEffect(() => {
    getLoginOptions()
      .then(setOptions)
      .catch(() => setOptions({ google: false, admin: true }));
    // 구글에서 돌아온 경우: 주소의 일회용 번호·오류를 읽고 주소는 깨끗이 지운다
    const q = new URLSearchParams(window.location.search);
    const code = q.get("google_code");
    const err = q.get("google_error");
    if (code || err) window.history.replaceState(null, "", window.location.pathname);
    if (err) setError(TEXT.errors[err] ?? TEXT.errors.failed);
    if (code) {
      setFinishing(true);
      googleFinish(code)
        .then((res) => {
          if (res.notice) setNotice(res.notice);
          else router.replace("/");
        })
        .catch((e: unknown) => setError(e instanceof Error ? e.message : TEXT.errors.failed))
        .finally(() => setFinishing(false));
    }
  }, [router]);

  async function onGoogle() {
    setBusy(true);
    setError(null);
    try {
      const { url } = await googleStart(`${window.location.origin}${window.location.pathname}`);
      window.location.href = url;
    } catch (e) {
      setError(e instanceof Error ? e.message : TEXT.errors.failed);
      setBusy(false);
    }
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username, password);
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError && err.status !== 401 ? err.message : TEXT.failed);
    } finally {
      setBusy(false);
    }
  }

  const field = { display: "block", width: "100%", padding: 8, marginTop: 4, boxSizing: "border-box" as const };
  const googleOn = options?.google ?? false;
  const adminOpen = showAdmin || (options !== null && !googleOn);

  return (
    <div style={{ display: "flex", justifyContent: "center", alignItems: "center", minHeight: "100vh", background: color.frame }}>
      <div style={{ width: 380, padding: 36, background: color.surface, borderRadius: 28, boxShadow: "0 12px 40px rgba(10, 40, 100, 0.25)" }}>
        <h1 style={{ fontSize: 22, marginTop: 0, color: color.primary }}>{TEXT.title}</h1>

        {finishing && <p style={{ color: color.muted }}>{TEXT.finishing}</p>}

        {notice ? (
          <>
            <p role="alert" style={{ color: color.warning }}>⚠ {notice}</p>
            <button type="button" className="primary" style={{ width: "100%", padding: 10 }} onClick={() => router.replace("/")}>
              {TEXT.continue}
            </button>
          </>
        ) : (
          <>
            {googleOn ? (
              <>
                <button
                  type="button"
                  className="primary"
                  disabled={busy || finishing}
                  onClick={() => void onGoogle()}
                  style={{ width: "100%", padding: 12, fontSize: 16 }}
                >
                  {busy && !adminOpen ? TEXT.googleBusy : TEXT.google}
                </button>
                <p style={{ margin: "8px 0 0", fontSize: 12, color: color.muted }}>{TEXT.googleHelp}</p>
              </>
            ) : (
              // 구글도 관리자도 설정이 없으면 "아래 관리자 로그인"이라고 하지 않는다 (관리자 칸이 안 보임)
              options !== null && <p style={{ fontSize: 13, color: color.muted }}>{options.admin ? TEXT.googleOff : TEXT.noLogin}</p>
            )}

            {googleOn && options?.admin && (
              <button
                type="button"
                onClick={() => setShowAdmin((v) => !v)}
                style={{ marginTop: 18, background: "none", border: "none", padding: 0, fontSize: 12, color: color.muted, textDecoration: "underline", cursor: "pointer" }}
              >
                {TEXT.adminToggle}
              </button>
            )}

            {adminOpen && options?.admin && (
              <form onSubmit={onSubmit} style={{ marginTop: 12 }}>
                <label style={{ display: "block", marginBottom: 12 }}>
                  {TEXT.username}
                  <input style={field} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
                </label>
                <label style={{ display: "block", marginBottom: 16 }}>
                  {TEXT.password}
                  <input
                    style={field}
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="current-password"
                    required
                  />
                </label>
                <button type="submit" disabled={busy} style={{ width: "100%", padding: 10 }}>
                  {busy ? TEXT.submitting : TEXT.submit}
                </button>
              </form>
            )}
          </>
        )}

        {error && (
          <p role="alert" style={{ color: color.danger, marginBottom: 0 }}>
            ⚠ {error}
          </p>
        )}
      </div>
    </div>
  );
}
