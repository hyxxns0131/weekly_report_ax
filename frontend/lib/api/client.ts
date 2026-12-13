// API 호출 공통 (KHS). 화면은 fetch를 직접 쓰지 않고 lib/api/<b1|b2>/<기능>.ts 함수만 쓴다.
// 로그인 토큰은 여기서 모든 요청에 자동으로 붙인다(C-08). 각 담당자는 따로 처리하지 않는다.

const LOCAL_API = "http://127.0.0.1:8000/api";
const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

// 백엔드 주소: NEXT_PUBLIC_API_BASE가 있으면 그것. 없으면 PC(localhost)에서는 127.0.0.1:8000,
// 배포 주소(Vercel)에서는 같은 주소의 /api (vercel.json이 /api를 백엔드로 보낸다, 12-13 KHS)
function apiBase(): string {
  const env = process.env.NEXT_PUBLIC_API_BASE;
  if (env) return env;
  if (typeof window === "undefined" || LOCAL_HOSTS.has(window.location.hostname)) return LOCAL_API;
  return "/api";
}
const TOKEN_KEY = "weekly_report_token";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export function getToken(): string | null {
  return typeof window === "undefined" ? null : window.sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.sessionStorage.removeItem(TOKEN_KEY);
}

function detailOf(body: unknown, fallback: string): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return fallback;
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${apiBase()}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "서버에 연결할 수 없습니다. 백엔드(uvicorn)가 켜져 있는지 확인해 주세요.");
  }

  if (res.status === 401 && !path.startsWith("/core/auth/login")) {
    clearToken();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login/";
    }
  }
  if (!res.ok) {
    const body: unknown = await res.json().catch(() => null);
    throw new ApiError(res.status, detailOf(body, `요청 실패 (${res.status})`));
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
