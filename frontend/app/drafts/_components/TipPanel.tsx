"use client";
// B2-07 오늘의 팁 (KHW, P2). 주제 고르기 → 초안 → 담당자가 다듬어 저장 → 보고서·메일 검역 정보 섹션.
// 근거 줄("근거:"/"출처:" + 링크)이 있어야 검역 정보 섹션에 들어간다. 초안은 저장한 뒤에만 쓰인다.
import { useEffect, useState } from "react";
import { AiBadge, Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import { getPastTips, getTip, getTopics, makeTipDraft, setTip } from "../../../lib/api/b2/tips";
import type { PastText, TipDraft, TipTopic } from "../../../lib/types/b2";
import { pastLabel } from "./pastLabel";
import { TipUploadDialog } from "./TipUploadDialog";

const TEXT = {
  title: "오늘의 팁",
  pick: "주제 고르기",
  week: "이번 주 자료에서",
  fixed: "고정 주제",
  // 지난 안내 (12/8 미팅 "지난 안내는 기간 제한 없이 다시 쓰기, 직접 쓴 안내도 함께", 12/9 KHW)
  past: "지난 안내 (예전 주에 저장한 글)",
  pastOverwrite: "입력한 팁 글이 고른 지난 안내로 바뀝니다. 계속할까요?",
  pastPicked: (week: string) =>
    `${week}에 쓴 안내를 넣었어요. 날짜·숫자·근거 링크가 지금도 맞는지 확인하고 [저장]을 눌러 주세요.`,
  pastFailed: "지난 안내를 불러오지 못했어요",
  draft: "초안 만들기",
  // SAMC 12/10 답 [4]-2: 올린 자료를 AI가 요약 (주제 고르기는 그대로 남김)
  upload: "AI활용 주간 검역 정보 만들기",
  uploadPut: "올린 자료로 만든 AI 요약을 넣었어요. 원문과 대조하고 출처 줄을 확인한 뒤 [저장]을 눌러 주세요.",
  save: "저장",
  remove: "팁 전체 빼기",
  basis: "근거 (그대로 붙음)",
  facts: "이번 주 원문 사실",
  ruleNote: "규칙 초안 · 담당자 확인 전",
  // 12/9 KHW: [저장]은 저장만 한다. 보고서는 화면 아래 [보고서 조립]·[보고서 재조립]을 눌러야 바뀐다.
  saved: "저장됨 · 아래 [보고서 조립](또는 [보고서 재조립])을 눌러야 미리보기·메일에 들어가요 ('주간 검역 정보 안내')",
  savedTopic: (title: string) => `저장됨 · '${title}' 주제 · 아래 [보고서 조립](또는 [보고서 재조립])을 눌러야 미리보기·메일에 들어가요`,
  inReport: "저장됨",
  droppedOut: "저장됨 · 이번 주 뺀 섹션이라 메일에 안 들어가요 · 넣으려면 위 '메일 섹션 순서'에서 [다시 넣기]",
  thisIn: "✓ 이 주제를 저장해 두었어요.",
  thisOut: "이 주제는 아직 저장하지 않았어요. 팁은 한 주에 한 주제만 들어가요(과거 메일과 같음). 이 주제로 바꾸려면 [초안 만들기] 뒤 [저장]을 눌러 주세요.",
  unsaved: "저장하지 않은 수정이 있습니다",
  overwrite: "입력한 팁 글이 새 초안으로 바뀝니다. 계속할까요?",
  leave: "오늘의 팁에 저장하지 않은 수정이 있습니다. 넘어가면 그 수정은 사라집니다. 계속할까요?",
  placeholder: "주제를 고르고 [초안 만들기]를 누르거나 직접 적어 주세요. 마지막에 \"근거:\" 또는 \"출처:\" 줄과 링크가 있어야 보고서에 들어갑니다.",
  weekError: "이번 주 자료를 읽지 못해 고정 주제만 보여 줍니다",
  suggested: "추천 주제(고정 주제를 주마다 돌아가며)로 규칙 초안을 미리 채웠어요. AI 초안은 [초안 만들기]를 눌러 주세요. 확인한 뒤 [저장]을 눌러야 들어갑니다.",
};

export function TipPanel({ runId, droppedThisWeek, onSaved }: {
  runId: number;
  droppedThisWeek: boolean; // 메일 섹션 순서에서 '주간 검역 정보 안내'를 이번 주 뺐으면 true
  onSaved: () => void;
}) {
  const [topics, setTopics] = useState<TipTopic[]>([]);
  const [weekError, setWeekError] = useState<string | null>(null);
  const [topicId, setTopicId] = useState("");
  const [text, setText] = useState("");
  const [saved, setSaved] = useState<string | null>(null);
  const [savedTopic, setSavedTopic] = useState<string | null>(null); // 보고서에 들어간 팁의 주제 (직접 쓴 글이면 null)
  const [draft, setDraft] = useState<TipDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [suggested, setSuggested] = useState(false); // 추천 주제로 미리 채운 초안인지
  const [past, setPast] = useState<PastText[]>([]);
  const [pastNote, setPastNote] = useState<string | null>(null);
  // 지난 안내에서 불러온 글의 주제 (undefined = 지난 안내를 불러오지 않음, null = 직접 쓴 글)
  const [pastTopic, setPastTopic] = useState<string | null | undefined>(undefined);
  const [uploadOpen, setUploadOpen] = useState(false);

  useEffect(() => {
    setPast([]);
    getPastTips(runId).then(setPast).catch((e) => setPastNote(`${TEXT.pastFailed} (${e instanceof Error ? e.message : ""})`));
  }, [runId]);

  // 저장한 팁이 없으면 추천 주제(고정 주제를 주마다 돌아가며, 12/5)를 골라 초안을 채워 둔다. 이번 주 주제는 목록에서 고른다.
  // 저장은 하지 않는다: 담당자가 확인하고 [저장]을 눌러야 검역 정보 섹션에 들어간다.
  useEffect(() => {
    let alive = true;
    void (async () => {
      const [t, s] = await Promise.all([
        getTopics(runId).catch(() => null),
        getTip(runId).catch(() => ({ tip: null, topic_id: null })),
      ]);
      if (!alive) return;
      setSaved(s.tip);
      setSavedTopic(s.tip ? s.topic_id : null);
      if (s.tip && s.topic_id) setTopicId(s.topic_id); // 다시 열면 보고서에 들어간 주제를 골라 둔다
      setText(s.tip ?? "");
      if (!t) return;
      setTopics(t.topics);
      setWeekError(t.week_error);
      if (s.tip || !t.suggested_id) return;
      setTopicId(t.suggested_id);
      const d = await makeTipDraft(runId, t.suggested_id, false).catch(() => null);
      if (alive && d) {
        setDraft(d);
        setText(d.text);
        setSuggested(true);
      }
    })();
    return () => { alive = false; };
  }, [runId]);

  const topic = topics.find((t) => t.id === topicId) ?? null;
  const dirty = text !== (saved ?? "");
  // 나갈 때 물을지: 손대지 않은 미리 채운 규칙 초안은 다시 열면 똑같이 만들어지니 묻지 않는다.
  // 담당자가 고친 글, AI 초안(다시 만들면 달라짐)은 묻는다.
  const untouchedPrefill = suggested && draft !== null && text === draft.text;
  const warnLeave = dirty && text.trim() !== "" && !untouchedPrefill;

  // 저장 안 한 팁이 있을 때 창을 닫거나(새로 고침 포함) 다른 메뉴로 가려 하면 먼저 묻는다 (DraftEditor와 같은 방식).
  useEffect(() => {
    if (!warnLeave) return;
    const onUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    const onLinkClick = (e: MouseEvent) => {
      const link = e.target instanceof Element ? e.target.closest("a[href]") : null;
      if (link && !window.confirm(TEXT.leave)) {
        e.preventDefault();
        e.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", onUnload);
    document.addEventListener("click", onLinkClick, true);
    return () => {
      window.removeEventListener("beforeunload", onUnload);
      document.removeEventListener("click", onLinkClick, true);
    };
  }, [warnLeave]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "실패");
    } finally {
      setBusy(false);
    }
  }

  const makeDraft = () => {
    if (!topic || (warnLeave && !window.confirm(TEXT.overwrite))) return;
    void run(async () => {
      const d = await makeTipDraft(runId, topic.id);
      setDraft(d);
      setText(d.text);
      setSuggested(false);
      setPastTopic(undefined);
      setPastNote(null);
    });
  };

  // 주제 고르기에서 '지난 안내'를 고르면 바로 글상자를 그 글로 바꾼다 (팁은 한 주에 한 주제)
  function pickPast(i: number) {
    const p = past[i];
    if (!p || (warnLeave && !window.confirm(TEXT.pastOverwrite))) return;
    setTopicId(p.topic_id && topics.some((t) => t.id === p.topic_id) ? p.topic_id : "");
    setDraft(null);
    setSuggested(false);
    setText(p.text);
    setPastTopic(p.topic_id);
    setPastNote(TEXT.pastPicked(p.week_label.replace(/^\d+년\s*/, "")));
  }

  // 'AI활용 주간 검역 정보 만들기' 창의 [글상자에 넣기]
  function putUpload(d: TipDraft) {
    if (warnLeave && !window.confirm(TEXT.overwrite)) return;
    setUploadOpen(false);
    setTopicId("");
    setDraft(d);
    setText(d.text);
    setSuggested(false);
    setPastTopic(undefined);
    setPastNote(TEXT.uploadPut);
  }

  const save = (value: string | null) => run(async () => {
    // 글을 만든 주제: 방금 만든 초안의 주제 → 저장해 둔 글을 고친 것이면 그 주제 → 직접 쓴 글이면 없음
    // 지난 안내를 불러왔으면 그 글의 주제 (12/9)
    const tid = value ? (draft?.topic_id ?? (pastTopic !== undefined ? pastTopic : savedTopic)) : null;
    await setTip(runId, value, tid);
    setSaved(value);
    setSavedTopic(tid);
    setText(value ?? "");
    setDraft(null);
    setSuggested(false);
    setPastTopic(undefined);
    setPastNote(null);
    onSaved();
  });

  const group = (kind: TipTopic["kind"]) => topics.filter((t) => t.kind === kind);
  const isIn = (t: TipTopic) => !!saved && t.id === savedTopic;
  const label = (t: TipTopic) => (isIn(t) ? `✓ ${t.title} (${TEXT.inReport})` : t.title);
  const savedTitle = topics.find((t) => t.id === savedTopic)?.title ?? null;

  return (
    <details style={{ marginBottom: 16, background: color.surface, border: `1px solid ${color.border}`, padding: 8 }}>
      <summary>
        {TEXT.title}{" "}
        {droppedThisWeek ? (
          saved && !dirty && <Badge tone="warning">{TEXT.droppedOut}</Badge>
        ) : (
          saved && !dirty && <Badge tone="success">{savedTitle ? TEXT.savedTopic(savedTitle) : TEXT.saved}</Badge>
        )}
        {dirty && <Badge tone="warning">{TEXT.unsaved}</Badge>}
      </summary>
      {weekError && <p style={{ color: color.warning }}>{TEXT.weekError} ({weekError})</p>}
      <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 8 }}>
        <select value={topicId} aria-label={TEXT.pick} onChange={(e) => {
          const v = e.target.value;
          if (v.startsWith("past:")) pickPast(Number(v.slice(5)));
          else setTopicId(v);
        }}>
          <option value="">{TEXT.pick}</option>
          <optgroup label={TEXT.fixed}>
            {group("fixed").map((t) => <option key={t.id} value={t.id}>{label(t)}</option>)}
          </optgroup>
          {group("week").length > 0 && (
            <optgroup label={TEXT.week}>
              {group("week").map((t) => <option key={t.id} value={t.id}>{label(t)}</option>)}
            </optgroup>
          )}
          {past.length > 0 && (
            <optgroup label={TEXT.past}>
              {past.map((p, i) => <option key={p.run_id} value={`past:${i}`}>{pastLabel(p)}</option>)}
            </optgroup>
          )}
        </select>
        <button type="button" disabled={busy || !topic} onClick={makeDraft}>{TEXT.draft}</button>
        <button type="button" className="primary" disabled={busy} onClick={() => setUploadOpen(true)}>{TEXT.upload}</button>
      </div>
      {uploadOpen && <TipUploadDialog runId={runId} onPut={putUpload} onClose={() => setUploadOpen(false)} />}
      {pastNote && <p style={{ margin: "8px 0 0", color: color.warning, fontSize: 13 }}>{pastNote}</p>}
      {topic && (
        <div style={{ color: color.muted, fontSize: 13, marginTop: 8 }}>
          {saved && (isIn(topic)
            ? <div style={{ color: color.success, fontWeight: 600 }}>{TEXT.thisIn}</div>
            : <div style={{ color: color.warning, fontWeight: 600 }}>{TEXT.thisOut}</div>)}
          <div>{topic.guide}</div>
          {topic.facts.length > 0 && <div>{TEXT.facts}: {topic.facts.join(" / ")}</div>}
          <div>{TEXT.basis}: {topic.basis.join(" ")}</div>
        </div>
      )}
      {draft && dirty && (
        <div style={{ marginTop: 8 }}>
          {draft.by_ai ? <AiBadge /> : <Badge tone="info">{TEXT.ruleNote}</Badge>}
          {suggested && <span style={{ marginLeft: 8, color: color.muted }}>{TEXT.suggested}</span>}
          {draft.warnings.length > 0 && (
            <ul style={{ color: color.warning, margin: "4px 0" }}>
              {draft.warnings.map((w) => <li key={w}>{w}</li>)}
            </ul>
          )}
        </div>
      )}
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={10}
        style={{ display: "block", width: "100%", marginTop: 8, boxSizing: "border-box" }} placeholder={TEXT.placeholder} />
      {error && <p style={{ color: color.danger }}>{error}</p>}
      <div style={{ marginTop: 8 }}>
        <button type="button" className="primary" disabled={busy || !text.trim()} onClick={() => void save(text)}>{TEXT.save}</button>{" "}
        <button type="button" disabled={busy || !saved} onClick={() => void save(null)}>{TEXT.remove}</button>
      </div>
    </details>
  );
}
