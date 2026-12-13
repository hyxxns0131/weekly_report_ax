"use client";
// 구글 드라이브 연결 상태 칸 (LSH, /collect · 12-12 KHS 요청 2·3).
// 오른쪽 고객사 칸 맨 위와 고객사 관리 팝업에 같이 둔다.
//   - 드라이브 폴더 이름 (ID 끝 4자리) · 마지막으로 받은 시각 · 못 올린 화주 n곳
//   - 대기·실패면 빨간 경고 + 원인(폴더 없음·폴더 못 찾음·권한 없음·로그인 안 됨)
//   - [드라이브에서 다시 받기]: 5분 기다리지 않고 바로 받는다. 화주 목록이 바뀌면 서버가 열린 주를 다시 판단한다
// 평소에는 한 줄 요약 + [드라이브 ▾]만 보이고, 누르면 자세히 펼친다(출처 ▾처럼, 12-12 사용자 요청).
// 문제가 있으면(대기·실패) 처음부터 펼쳐 둔다. 접어도 요약 줄은 빨갛게 남는다.
import { useCallback, useEffect, useState } from "react";
import { color, space } from "../../../components/ui/tokens";
import { getManualStatus, reloadCustomers, syncManualCustomers } from "../../../lib/api/b1/settings";
import type { CustomerStoreStatus } from "../../../lib/types/b1";

const TEXT = {
  title: "구글 드라이브 연결",
  open: "드라이브 ▾",
  close: "드라이브 ▴",
  okShort: "✔ 드라이브 연결됨",
  badShort: (n: number) => `✖ 드라이브 문제${n > 0 ? ` · 못 올린 화주 ${n}곳` : ""}`,
  localShort: "ⓘ 이 PC에만 저장",
  folder: "드라이브 폴더",
  folderUnknown: "이름 확인 안 됨",
  tail: (t: string) => `(ID 끝 ${t})`,
  syncedAt: "마지막으로 받은 시각",
  never: "아직 없음",
  unsent: "못 올린 화주",
  count: (n: number) => `${n}곳`,
  ok: "✔ 연결됨 · 다른 PC에서 고친 화주는 5분마다 받아 옵니다.",
  waiting: "✖ 드라이브 저장 대기",
  failed: "✖ 드라이브 연결 문제",
  localOnly: "ⓘ 드라이브 고객사 폴더가 설정되지 않아 이 PC에만 저장됩니다.",
  retry: "드라이브에 다시 올리기",
  reload: "드라이브에서 다시 받기",
  reloading: "받는 중…",
  reloaded: (n: number) =>
    n > 0
      ? `✔ 다시 받았습니다. 화주 목록이 바뀌어 열린 주 ${n}개를 다시 판단했습니다.`
      : "✔ 다시 받았습니다. 바뀐 화주는 없습니다.",
};

const when = (at: string | null) => (at ? at.replace("T", " ").slice(0, 16) : TEXT.never);
const row = { display: "flex", gap: space.xs, flexWrap: "wrap" as const, alignItems: "baseline" };

/** watch가 바뀌면(고객사 목록을 다시 읽으면) 상태도 다시 읽는다. onChanged: 고객사·이번 주 판단 다시 읽기 */
export function DriveStatusBox({ watch, onChanged }: { watch?: unknown; onChanged: () => void }) {
  const [store, setStore] = useState<CustomerStoreStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [open, setOpen] = useState<boolean | null>(null); // null = 아직 안 누름 → 문제 있으면 펼침

  const load = useCallback(() => {
    getManualStatus().then(setStore).catch(() => setStore(null));
  }, []);
  useEffect(load, [load, watch]);

  async function act(job: () => Promise<CustomerStoreStatus>, done?: (s: CustomerStoreStatus) => string) {
    setErr("");
    setMsg("");
    setBusy(true);
    try {
      const s = await job();
      setStore(s);
      if (done) setMsg(done(s));
      onChanged();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "오류");
    } finally {
      setBusy(false);
    }
  }

  if (!store) return null;
  const local = store.where === "local";
  const bad = !local && (store.pending || store.cause !== "");
  const tone = local ? color.muted : bad ? color.danger : color.success;
  const shown = open ?? bad;
  const head = (
    <div style={{ display: "flex", alignItems: "center", gap: space.xs }}>
      <small style={{ fontWeight: 700, color: tone }}>
        {local ? TEXT.localShort : bad ? TEXT.badShort(store.pending_count) : TEXT.okShort}
      </small>
      <button
        type="button"
        aria-expanded={shown}
        onClick={() => setOpen(!shown)}
        style={{ marginLeft: "auto", fontSize: 12, padding: "2px 8px" }}
      >
        {shown ? TEXT.close : TEXT.open}
      </button>
    </div>
  );
  if (!shown)
    return (
      <div style={{ display: "grid", gap: 2 }}>
        {head}
        {msg && !err && <small style={{ color: color.success, fontWeight: 700 }}>{msg}</small>}
      </div>
    );
  return (
    <div style={{ display: "grid", gap: 4 }}>
      {head}
      <div style={{ display: "grid", gap: 4, padding: space.sm, borderRadius: 8, border: `2px solid ${tone}55`, background: `${tone}0d`, fontSize: 13 }}>
        <strong>{TEXT.title}</strong>
        {local ? (
          <small style={{ color: color.muted }}>{TEXT.localOnly}</small>
        ) : (
          <>
            <div style={row}>
              <span style={{ color: color.muted }}>{TEXT.folder}:</span>
              <strong>{store.folder_name ?? TEXT.folderUnknown}</strong>
              <small style={{ color: color.muted }}>{TEXT.tail(store.folder_tail)}</small>
            </div>
            <div style={row}>
              <span style={{ color: color.muted }}>{TEXT.syncedAt}:</span>
              <strong>{when(store.synced_at)}</strong>
            </div>
            <div style={row}>
              <span style={{ color: color.muted }}>{TEXT.unsent}:</span>
              <strong style={{ color: store.pending_count > 0 ? color.danger : undefined }}>{TEXT.count(store.pending_count)}</strong>
            </div>
            {bad ? (
              <div role="alert" style={{ display: "grid", gap: 2, color: color.danger }}>
                <strong>
                  {store.pending ? TEXT.waiting : TEXT.failed} · {store.cause_text}
                </strong>
                {store.message && <small style={{ color: color.muted }}>{store.message}</small>}
              </div>
            ) : (
              <small style={{ color: color.success }}>{TEXT.ok}</small>
            )}
            <div style={{ display: "flex", gap: space.xs, flexWrap: "wrap" }}>
              <button
                type="button"
                disabled={busy}
                onClick={() => void act(reloadCustomers, (s) => TEXT.reloaded("rejudged_runs" in s ? Number(s.rejudged_runs) : 0))}
                style={{ fontSize: 12, fontWeight: 700 }}
              >
                {busy ? TEXT.reloading : TEXT.reload}
              </button>
              {store.pending && (
                <button type="button" disabled={busy} onClick={() => void act(syncManualCustomers)} style={{ fontSize: 12 }}>
                  {TEXT.retry}
                </button>
              )}
            </div>
          </>
        )}
        {msg && !err && <small style={{ color: color.success, fontWeight: 700 }}>{msg}</small>}
        {err && (
          <small role="alert" style={{ color: color.danger, fontWeight: 700 }}>
            ✖ {err}
          </small>
        )}
      </div>
    </div>
  );
}
