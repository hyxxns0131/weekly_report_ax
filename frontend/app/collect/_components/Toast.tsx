"use client";
// 화면 아래 잠깐 뜨는 알림 + [되돌리기] (LSH, /collect · 12-08 B1).
// 늘 보이던 ⚠ 경고문 대신, 그 일이 생긴 순간에만 한 번 알린다.
// 카드는 다른 묶음으로 옮겨지며 사라질 수 있어서, 알림은 카드 밖(ToastHost)에서 그린다.
import { useEffect, useState } from "react";
import { color, space } from "../../../components/ui/tokens";

const EVENT = "b1-toast";
const SHOW_MS = 5000;
const TEXT = { undo: "되돌리기", close: "닫기" };

type Toast = { message: string; undo?: () => Promise<void> | void };

export function showToast(message: string, undo?: Toast["undo"]): void {
  window.dispatchEvent(new CustomEvent<Toast>(EVENT, { detail: { message, undo } }));
}

export function ToastHost() {
  const [toast, setToast] = useState<Toast | null>(null);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const on = (e: Event) => {
      setToast((e as CustomEvent<Toast>).detail);
      clearTimeout(timer);
      timer = setTimeout(() => setToast(null), SHOW_MS);
    };
    window.addEventListener(EVENT, on);
    return () => {
      window.removeEventListener(EVENT, on);
      clearTimeout(timer);
    };
  }, []);
  if (!toast) return null;
  return (
    <div
      role="status"
      style={{
        position: "fixed",
        left: "50%",
        bottom: 24,
        transform: "translateX(-50%)",
        zIndex: 1000,
        display: "flex",
        alignItems: "center",
        gap: space.md,
        padding: `${space.sm}px ${space.md}px`,
        background: "#323232",
        color: "#fff",
        borderRadius: 10,
        boxShadow: "0 4px 16px rgba(0,0,0,.25)",
        fontSize: 14,
      }}
    >
      <span>{toast.message}</span>
      {toast.undo && (
        <button
          type="button"
          onClick={() => {
            const undo = toast.undo;
            setToast(null);
            void undo?.();
          }}
          style={{ all: "unset", cursor: "pointer", color: "#8ab4f8", fontWeight: 700 }}
        >
          {TEXT.undo}
        </button>
      )}
      <button type="button" aria-label={TEXT.close} onClick={() => setToast(null)} style={{ all: "unset", cursor: "pointer", color: color.border }}>
        ✕
      </button>
    </div>
  );
}
