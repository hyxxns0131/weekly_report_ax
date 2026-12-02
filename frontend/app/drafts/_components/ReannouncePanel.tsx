"use client";
// B2-01 섹션 2 법령 재안내 글 (KHW). 오늘의 팁(섹션 3) 칸과 같은 모양으로 보고서 위에 둔다.
// - 새 개정이 없는 주: 섹션 2에 재안내 글만 들어간다.
// - 새 개정이 있는 주: 개정 목록 아래에 후순위로 붙는다 ("이전에 안내드린 개정 사항도 다시 안내드립니다").
// - 저장·빼기 뒤에는 부모(page.tsx)가 보고서를 다시 조립한다.
import { useEffect, useState } from "react";
import { Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import { getReannounce, setReannounce } from "../../../lib/api/b2/report";

const TEXT = {
  title: "법령 재안내 (섹션 2)",
  help:
    "지난 개정을 다시 알리고 싶을 때 씁니다. 새 개정이 없는 주에는 섹션 2에 이 글만, 새 개정이 있는 주에는 개정 목록 아래에 붙습니다. 고시명·번호·조항·시행일·출처 링크를 함께 적고, 실제 메일처럼 마지막에 \"# 요약 :\" 한 줄로 바뀐 점을 정리해 주세요.",
  placeholder:
    "예)\n이전에 안내드린 「○○ 고시」(제2026-00호, 시행 2026-00-00)의 개정 사항을 다시 안내드립니다.\n1. 대상 제품: …\n2. 조건: …\n# 요약 : 기존에는 … 이번 개정으로 … 하셔야 합니다.\n출처: https://…",
  hasNewLaw: "이번 주는 새로 시행된 개정이 있어요. 재안내 글은 개정 목록 아래에 후순위로 붙어요.",
  save: "섹션 2에 넣기",
  clear: "빼기",
  saved: "저장됨 · 보고서를 다시 조립하면 섹션 2에 들어갑니다",
  savedUnused: "저장됨 · 새 개정 목록 아래에 들어갑니다",
  unsaved: "저장하지 않은 수정이 있습니다",
  done: "저장하고 보고서를 다시 조립했어요.",
  removed: "재안내 글을 뺐어요. 보고서를 다시 조립했어요.",
  failed: "저장하지 못했어요",
};

export function ReannouncePanel({
  runId,
  hasNewLaw,
  onSaved,
}: {
  runId: number;
  hasNewLaw: boolean | null; // 보고서를 아직 조립하지 않았으면 null (모름)
  onSaved: () => Promise<void>;
}) {
  const [saved, setSaved] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getReannounce(runId)
      .then((r) => {
        setSaved(r.text);
        setText(r.text ?? "");
      })
      .catch(() => setSaved(null));
  }, [runId]);

  const dirty = text.trim() !== (saved ?? "");

  async function save(value: string | null) {
    setBusy(true);
    setNote(null);
    try {
      await setReannounce(runId, value);
      setSaved(value);
      if (value === null) setText("");
      await onSaved();
      setNote(value === null ? TEXT.removed : TEXT.done);
    } catch (e) {
      setNote(`${TEXT.failed}: ${e instanceof Error ? e.message : ""}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <details style={{ marginBottom: 16, background: color.surface, border: `1px solid ${color.border}`, padding: 8 }}>
      <summary>
        {TEXT.title}{" "}
        {saved && !dirty && <Badge tone="success">{hasNewLaw ? TEXT.savedUnused : TEXT.saved}</Badge>}
        {dirty && <Badge tone="warning">{TEXT.unsaved}</Badge>}
      </summary>
      <p style={{ margin: "8px 0", color: color.muted, fontSize: 13 }}>{TEXT.help}</p>
      {hasNewLaw && <p style={{ margin: "0 0 8px", color: color.muted, fontSize: 13 }}>{TEXT.hasNewLaw}</p>}
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={7}
        placeholder={TEXT.placeholder}
        style={{ display: "block", width: "100%", boxSizing: "border-box", marginBottom: 8 }}
      />
      <button type="button" className="primary" disabled={busy || !text.trim() || !dirty} onClick={() => save(text.trim())}>
        {TEXT.save}
      </button>{" "}
      <button type="button" disabled={busy || !saved} onClick={() => save(null)}>
        {TEXT.clear}
      </button>
      {note && <span role="status" style={{ marginLeft: 8, fontSize: 13, color: color.muted }}>{note}</span>}
    </details>
  );
}
