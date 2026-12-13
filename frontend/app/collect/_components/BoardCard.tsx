// 보드 카드 공통 틀 (LSH, /collect). 위 작은 꼬리표 → 제목 줄 → 내용 → 아래 상태 줄.
// 색은 components/ui/tokens.ts만 쓴다.
import type { CSSProperties, ReactNode } from "react";
import { color, space } from "../../../components/ui/tokens";

export const CARD_WIDTH = 440; // 카드 최소 너비. 넓은 화면에서는 늘어난다
export const CARD_HEIGHT = 230;

export function BoardCard({
  tag,
  icon,
  title,
  subtitle,
  badge,
  help,
  footer,
  children,
  style,
}: {
  tag: string;
  icon: string;
  title: string;
  subtitle?: string; // 제목 옆 작은 글씨 (예: 고객사 페르소나)
  badge?: ReactNode; // 제목 앞 스티커 (예: 가상)
  help?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
  style?: CSSProperties;
}) {
  return (
    <article style={{ position: "relative", paddingTop: 14, ...style }}>
      <span
        style={{
          position: "absolute",
          top: 0,
          left: 12,
          padding: "1px 8px",
          borderRadius: 6,
          background: color.primarySoft,
          border: `1px solid ${color.border}`,
          color: color.info,
          fontWeight: 700,
        }}
      >
        <small>{tag}</small>
      </span>
      <div
        style={{
          height: "100%",
          display: "flex",
          flexDirection: "column",
          gap: space.sm,
          padding: `${space.md}px ${space.md}px ${space.sm}px`,
          background: color.surface,
          border: `1px solid ${color.border}`,
          borderRadius: 12,
          boxShadow: `0 1px 3px ${color.border}`,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: space.sm }}>
          <span aria-hidden>{icon}</span>
          <strong style={{ flex: 1, minWidth: 0 }}>
            {badge}
            {title}
            {subtitle && <small style={{ marginLeft: space.xs, fontWeight: 400, color: color.muted }}>{subtitle}</small>}
          </strong>
          {help}
        </div>
        <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: space.sm, minHeight: 0 }}>
          {children}
        </div>
        {footer && (
          <div style={{ color: color.muted, borderTop: `1px solid ${color.border}`, paddingTop: space.xs }}>
            <small>{footer}</small>
          </div>
        )}
      </div>
    </article>
  );
}

/** "가상" 스티커: 시연용 더미 고객사·자료 표시. 점선 테두리라 실제 자료와 헷갈리지 않는다. */
export function VirtualBadge({ title = "시연용 가상 데이터 (실제 고객사·신고 아님)" }: { title?: string }) {
  return (
    <span
      title={title}
      style={{
        display: "inline-block",
        marginRight: space.xs,
        padding: "0 6px",
        borderRadius: 4,
        border: `1px dashed ${color.warning}`,
        color: color.warning,
        background: `${color.warning}12`,
        fontSize: 11,
        fontWeight: 700,
        verticalAlign: "middle",
      }}
    >
      가상
    </span>
  );
}

/** 카드 안 회색 상자 (사진의 URL·본문 칸 모양). */
export function InnerBox({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return (
    <div
      style={{
        padding: `${space.xs}px ${space.sm}px`,
        background: color.background,
        border: `1px solid ${color.border}`,
        borderRadius: 8,
        ...style,
      }}
    >
      {children}
    </div>
  );
}
