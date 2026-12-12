"use client";
// 맨 위 줄 팀 공유 표시 (core/sync, 12/12 HS). 10초마다 상태를 보고,
// 다른 PC에서 바뀐 내용을 받으면 [새로 고침] 버튼을 띄운다(고치던 글이 날아가지 않게 자동으로 다시 그리지 않는다).
import { useEffect, useRef, useState } from "react";
import { getSync } from "../../lib/api/core";
import type { SyncStatus } from "../../lib/types/core";

const TEXT = {
  on: "팀 공유",
  off: "이 PC만 (공유 꺼짐)",
  error: "공유 확인 필요",
  changed: "다른 PC에서 바뀐 내용이 있어요",
  reload: "새로 고침",
  lastOk: "마지막으로 맞춘 시각",
};
const POLL_MS = 10_000;

export function SyncPill() {
  const [st, setSt] = useState<SyncStatus | null>(null);
  const [changed, setChanged] = useState(false);
  const first = useRef<number | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () =>
      getSync()
        .then((s) => {
          if (!alive) return;
          setSt(s);
          if (first.current === null) first.current = s.version;
          else if (s.version > first.current) setChanged(true);
        })
        .catch(() => undefined);
    load();
    const t = window.setInterval(load, POLL_MS);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, []);

  if (!st) return null;
  if (!st.enabled) {
    return (
      <span className="sync-pill off" title={st.message}>
        {TEXT.off}
      </span>
    );
  }
  if (changed) {
    return (
      <button type="button" className="sync-pill changed" onClick={() => window.location.reload()}>
        {TEXT.changed} · {TEXT.reload}
      </button>
    );
  }
  const time = st.last_ok_at ? st.last_ok_at.slice(11, 16) : "";
  return st.last_error ? (
    <span className="sync-pill error" title={st.last_error}>
      {TEXT.error}
    </span>
  ) : (
    <span className="sync-pill" title={time ? `${TEXT.lastOk} ${time}` : st.message}>
      ⇄ {TEXT.on}
    </span>
  );
}
