"use client";
// [Gmail 임시보관함에 넣기] 결과: 넣음 / 건너뜀 / 실패를 메일마다.

import { Badge } from "../../../components/ui/Badge";
import type { AutoGmailOut } from "../../../lib/types/core";

const TONE = { saved: "success", skipped: "warning", failed: "danger" } as const;
const WORD = { saved: "넣음", skipped: "건너뜀", failed: "실패" } as const;

export function GmailResult({ out }: { out: AutoGmailOut }) {
  return (
    <div style={{ marginTop: 12, fontSize: 13 }}>
      <b>
        임시보관함에 {out.saved}통 넣음
        {out.skipped ? ` · ${out.skipped}통 건너뜀` : ""}
        {out.failed ? ` · ${out.failed}통 실패` : ""}
      </b>
      <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
        {out.items.map((i) => (
          <li key={i.draft_id}>
            <Badge tone={TONE[i.result]}>{WORD[i.result]}</Badge> {i.subject} · {i.message}
            {i.warnings.length > 0 && (
              <ul style={{ margin: "2px 0 0", paddingLeft: 18, color: "#9a5b00", fontSize: 12 }}>
                {i.warnings.map((w) => <li key={w}>{w}</li>)}
              </ul>
            )}
          </li>
        ))}
      </ul>
      {out.law_log && <div style={{ marginTop: 6, color: "#5b6b82", fontSize: 12 }}>{out.law_log}</div>}
    </div>
  );
}
