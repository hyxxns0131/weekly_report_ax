"use client";
// B2-04 표·글 꾸밈 사용법 (12/4 KHW): 회색 안내 줄 대신 [?]에 마우스를 올리면(또는 Tab으로 고르면)
// 오른쪽에 사용법 상자를 띄운다. 누르는 팝업이 아니라 마우스를 떼면 사라진다.
// [?]와 상자 사이 틈은 상자의 투명한 왼쪽 여백이라, 마우스를 상자로 옮겨도 닫히지 않는다 (12/4 KHW).
// 두 칸으로 나눠 길게 늘어지지 않게(스크롤 없이) 한다.
import { type CSSProperties, useRef, useState } from "react";
import { color } from "../../../components/ui/tokens";

const TITLE = "표·꾸밈 사용법";

// 12/4 KHW: 본문과 겹쳐 글이 많아 어지럽다 → 버튼에 마우스를 올리면 나오는 설명과 겹치는 것은 빼고 짧게.
const GROUPS: { title: string; items: [string, string][] }[] = [
  {
    title: "표 고치기",
    items: [
      ["엑셀 붙여넣기", "표 칸에 → 값만 채움 · 본문에 → 새 표"],
      ["행 옮기기", "⋮⋮ 끌기 · Alt+↑/↓"],
    ],
  },
  {
    title: "칸 합치기",
    items: [
      ["여러 칸 고르기", "Shift+클릭"],
      ["⬆ 위와 · ⬅ 왼쪽과", "바로 위 · 바로 왼쪽 칸과 합침"],
      ["풀기", "합친 칸 나누기 (회색 칸에 글자를 쳐도 풀림)"],
    ],
  },
  {
    title: "단축키",
    items: [
      ["Ctrl+B · Ctrl+U", "굵게 · 밑줄"],
      ["Alt+Enter", "표 칸 안 줄바꿈"],
    ],
  },
  {
    title: "본문 기호 (메일엔 안 보여요)",
    items: [
      ["== ** __", "형광펜 · 굵게 · 밑줄"],
      ["^  <  //", "위와 합침 · 왼쪽과 합침 · 줄바꿈"],
      ["\\^  \\<", "기호 글자 그대로 (칸에 이것만 쓸 때)"],
    ],
  },
];

// 바깥 칸: [?] 바로 오른쪽에 붙고, 왼쪽 8px은 투명한 다리 (마우스가 지나가도 닫히지 않게)
const BRIDGE: CSSProperties = { position: "absolute", left: "100%", top: -6, zIndex: 30, paddingLeft: 8 };
const BOX: CSSProperties = {
  width: 560, // [?] 오른쪽: 왼쪽의 버튼들을 가리지 않는다
  maxWidth: "calc(100vw - 120px)",
  display: "grid",
  gridTemplateColumns: "1fr 1fr",
  columnGap: 18,
  padding: "10px 14px",
  background: color.card,
  border: `1px solid ${color.border}`,
  borderRadius: 10,
  boxShadow: "0 6px 20px rgba(29, 41, 57, 0.15)",
  fontSize: 12.5,
  lineHeight: 1.5,
  color: color.text,
  textAlign: "left",
  fontWeight: 400,
};

export function HelpTip() {
  const [show, setShow] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const open = () => {
    if (timer.current) clearTimeout(timer.current);
    setShow(true);
  };
  // 마우스가 잠깐 벗어나도 바로 닫지 않는다 (0.25초 안에 돌아오면 그대로)
  const close = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setShow(false), 250);
  };
  return (
    <span
      style={{ position: "relative", display: "inline-block", marginLeft: 8, verticalAlign: "middle" }}
      onMouseEnter={open}
      onMouseLeave={close}
    >
      <span
        role="button"
        tabIndex={0}
        aria-label={TITLE}
        aria-expanded={show}
        onFocus={open}
        onBlur={close}
        style={{
          display: "inline-flex",
          alignItems: "center",
          justifyContent: "center",
          width: 22,
          height: 22,
          borderRadius: "50%",
          border: `1px solid ${color.border}`,
          background: color.frame,
          color: color.muted,
          fontSize: 13,
          fontWeight: 700,
          cursor: "help",
          userSelect: "none",
        }}
      >
        ?
      </span>
      {show && (
        <div style={BRIDGE}>
        <div role="tooltip" style={BOX}>
          <div style={{ gridColumn: "1 / -1", fontWeight: 700, fontSize: 13.5 }}>{TITLE}</div>
          {[GROUPS.slice(0, 2), GROUPS.slice(2)].map((half, h) => (
          <div key={h}>
          {half.map((grp) => (
            <div key={grp.title} style={{ marginTop: 8 }}>
              <div style={{ fontWeight: 700, color: color.primary, marginBottom: 2 }}>{grp.title}</div>
              <table style={{ borderCollapse: "collapse", width: "100%" }}>
                <tbody>
                  {grp.items.map(([k, v]) => (
                    <tr key={k}>
                      <td style={{ padding: "2px 8px 2px 0", whiteSpace: "nowrap", verticalAlign: "top", fontWeight: 600 }}>
                        <code style={{ fontFamily: "inherit" }}>{k}</code>
                      </td>
                      <td style={{ padding: "2px 0", color: color.muted }}>{v}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
          </div>
          ))}
        </div>
        </div>
      )}
    </span>
  );
}
