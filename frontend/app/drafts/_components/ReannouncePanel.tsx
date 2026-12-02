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
  // [섹션 2에 넣기]가 저장 뒤 보고서를 자동으로 다시 조립하므로 "들어가 있어요"로 쓴다.
  saved: "저장됨 · 보고서 섹션 2에 들어가 있어요 (메일에는 [메일 초안 만들기] 때 반영)",
  savedUnused: "저장됨 · 보고서 섹션 2의 새 개정 목록 아래에 들어가 있어요 (메일에는 [메일 초안 만들기] 때 반영)",
  unsaved: "저장하지 않은 수정이 있습니다",
  done: "저장하고 보고서를 다시 조립했어요.",
  removed: "재안내 글을 뺐어요. 보고서를 다시 조립했어요.",
  savedNotBuilt:
    "저장은 했지만 보고서를 다시 조립하지 못했어요. 화면 위 오류를 확인한 뒤 [보고서 조립]을 다시 눌러 주세요.",
  failed: "저장하지 못했어요",
  loadFailed:
    "저장된 재안내 글을 불러오지 못했어요. 이미 저장한 글이 있을 수 있으니, 새로 쓰기 전에 화면을 새로 고쳐 주세요.",
};

export function ReannouncePanel({
  runId,
  hasNewLaw,
  onSaved,
}: {
  runId: number;
  hasNewLaw: boolean | null; // 보고서를 아직 조립하지 않았으면 null (모름)
  onSaved: () => Promise<boolean>; // 보고서를 다시 조립했으면 true
}) {
  const [saved, setSaved] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    setLoadError(null);
    getReannounce(runId)
      .then((r) => {
        setSaved(r.text);
        setText(r.text ?? "");
      })
      .catch((e) => {
        // 조용히 빈 칸으로 두면 "저장된 글이 없다"고 오해할 수 있어 알려 준다
        setSaved(null);
        setLoadError(e instanceof Error ? e.message : "");
      });
  }, [runId]);

  const dirty = text.trim() !== (saved ?? "");

  async function save(value: string | null) {
    setBusy(true);
    setNote(null);
    try {
      await setReannounce(runId, value);
      setSaved(value);
      setLoadError(null);
      if (value === null) setText("");
      const built = await onSaved();
      setNote(!built ? TEXT.savedNotBuilt : value === null ? TEXT.removed : TEXT.done);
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
      {loadError !== null && (
        <p role="alert" style={{ margin: "0 0 8px", color: color.danger, fontSize: 13 }}>
          {TEXT.loadFailed}{loadError && ` (${loadError})`}
        </p>
      )}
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
