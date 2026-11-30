"use client";
// B2-06 누락·과다·틀린 판단 (KHW). 끝의 [원인 태그]는 배지로 보여 준다.
import { useState } from "react";
import { Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import type { EvalResult } from "../../../lib/types/core";
import { splitTags } from "./format";

export function MissTabs({ result }: { result: EvalResult }) {
  const tabs = [
    ["누락 항목", result.missed_items],
    ["과다 항목", result.extra_items],
    ["틀린 고객사 판단", result.wrong_matches],
  ] as const;
  const [tab, setTab] = useState(0);
  const list = tabs[tab][1];
  return (
    <div style={{ marginTop: 16 }}>
      {tabs.map(([name, l], i) => (
        <button key={name} type="button" onClick={() => setTab(i)} className={tab === i ? "primary" : undefined} style={{ marginRight: 6 }}>
          {name} ({l.length})
        </button>
      ))}
      {list.length === 0 ? (
        <p style={{ color: color.muted }}>없음</p>
      ) : (
        <ul style={{ paddingLeft: 18 }}>
          {list.map((x) => {
            const { text, tags } = splitTags(x);
            return (
              <li key={x} style={{ margin: "6px 0" }}>
                {text}{" "}
                {tags.map((t) => (
                  <span key={t} style={{ marginLeft: 4 }}>
                    <Badge tone="warning">{t}</Badge>
                  </span>
                ))}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
