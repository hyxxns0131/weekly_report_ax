"use client";
// /collect 팝업 틀 (LSH, 12-03). 고객사 키워드 등록·고객사별 요약·이번 주 항목 확인하기가 같이 쓴다.
// 닫기: [닫기 ✕], Esc, 바깥 회색 부분 누르기.
import { useEffect, type ReactNode } from "react";
import { color, space } from "../../../components/ui/tokens";

const TEXT = { close: "닫기 ✕" };

export function Modal({
  title,
  help,
  onClose,
  children,
}: {
  title: string;
  help?: ReactNode; // 제목 옆 ? 말풍선
  onClose: () => void;
  children: ReactNode;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(15, 23, 42, 0.45)",
        zIndex: 1000,
        display: "flex",
        justifyContent: "center",
        alignItems: "flex-start",
        padding: "40px 16px",
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width: "min(1100px, 100%)",
          maxHeight: "calc(100vh - 80px)",
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
          background: color.background,
          borderRadius: 16,
          boxShadow: color.shadow,
        }}
      >
        {/* 제목 줄은 고정, 아래 내용만 스크롤 → [닫기]가 늘 오른쪽 위에 보인다 (12-03) */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: space.sm,
            padding: `${space.md}px ${space.lg}px`,
            borderBottom: `1px solid ${color.border}`,
            flexShrink: 0,
          }}
        >
          <h2 style={{ margin: 0, fontSize: 20 }}>{title}</h2>
          {help}
          <span style={{ flex: 1 }} />
          <button type="button" onClick={onClose}>
            {TEXT.close}
          </button>
        </div>
        <div style={{ overflow: "auto", padding: space.lg }}>{children}</div>
      </div>
    </div>
  );
}
