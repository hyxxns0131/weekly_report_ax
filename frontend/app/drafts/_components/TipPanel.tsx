"use client";
// B2-07 오늘의 팁 (KHW, P2). 주제 고르기 → 초안 → 담당자가 다듬어 저장 → 보고서·메일 검역 정보 섹션.
// 근거 줄("근거:"/"출처:" + 링크)이 있어야 검역 정보 섹션에 들어간다. 초안은 저장한 뒤에만 쓰인다.
// 12/10 KHW 인수인계: [분야 ▾][주제 ▾] 두 단계 · [+ 주제 추가]·[고치기]·[지우기] ·
// [📚 지난 팁 불러오기 ▾]를 따로 둔다(법령 재안내 칸과 같은 모양). '이번 주 자료에서' 주제는 지웠다.
import { useCallback, useEffect, useState } from "react";
import { AiBadge, Badge } from "../../../components/ui/Badge";
import { color } from "../../../components/ui/tokens";
import { deleteTipTopic, getPastTips, getTip, getTopics, makeTipDraft, setTip } from "../../../lib/api/b2/tips";
import type { PastText, TipDraft, TipTopic } from "../../../lib/types/b2";
import { TipTopicDialog } from "./TipTopicDialog";
import { TipUploadDialog } from "./TipUploadDialog";

const TEXT = {
  title: "오늘의 팁",
  pick: "주제 고르기",
  category: "분야",
  allCategories: "분야 전체",
  addTopic: "+ 주제 추가",
  editTopic: "고치기",
  deleteTopic: "지우기",
  deleteConfirm: (title: string) => `'${title}' 주제를 지울까요? 이 주제로 예전에 쓴 글은 '지난 팁'에 그대로 남아요.`,
  changedOn: (d: string) => `기준 바뀐 날짜: ${d}`,
  // 지난 팁 (12/8 미팅 "지난 안내는 기간 제한 없이 다시 쓰기", 12/10 KHW: 재안내처럼 따로 고르기)
  past: "📚 지난 팁 불러오기",
  noPast: "아직 불러올 지난 팁 글이 없어요.",
  olderLine: "└ 예전 글",
  pastMail: (week: string | null, sent: string | null) => `과거 메일 ${week ?? ""} (${sent ?? "?"})`,
  pastSent: (sent: string | null) => (sent ? `${sent} 보냄` : "보내기 전"),
  pastWeeks: (n: number) => `${n}주에 씀`,
  pastOverwrite: "입력한 팁 글이 고른 지난 글로 바뀝니다. 계속할까요?",
  pastPicked: (when: string) =>
    `${when}에 쓴 글을 넣었어요. 날짜·숫자·근거 링크가 지금도 맞는지 확인하고 [저장]을 눌러 주세요.`,
  pastFailed: "지난 팁을 불러오지 못했어요",
  sameTopic: (n: number) => `이 주제로 쓴 지난 글 ${n}개`,
  sameTopicLoad: "불러오기",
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
  suggested: "추천 주제(고정 주제를 주마다 돌아가며)로 규칙 초안을 미리 채웠어요. AI 초안은 [초안 만들기]를 눌러 주세요. 확인한 뒤 [저장]을 눌러야 들어갑니다.",
};

export function TipPanel({ runId, droppedThisWeek, onSaved }: {
  runId: number;
  droppedThisWeek: boolean; // 메일 섹션 순서에서 '주간 검역 정보 안내'를 이번 주 뺐으면 true
  onSaved: () => void;
}) {
  const [topics, setTopics] = useState<TipTopic[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [category, setCategory] = useState(""); // "" = 분야 전체
  const [dialog, setDialog] = useState<TipTopic | "add" | null>(null);
  const [topicId, setTopicId] = useState("");
  const [text, setText] = useState("");
  const [saved, setSaved] = useState<string | null>(null);
  const [savedTopic, setSavedTopic] = useState<string | null>(null); // 보고서에 들어간 팁의 주제 (직접 쓴 글이면 null)
  const [draft, setDraft] = useState<TipDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [suggested, setSuggested] = useState(false); // 추천 주제로 미리 채운 초안인지
  const [past, setPast] = useState<PastText[] | null>(null); // null = 불러오는 중
  const [pastWarn, setPastWarn] = useState("");
  const [pastNote, setPastNote] = useState<string | null>(null);
  // 지난 안내에서 불러온 글의 주제 (undefined = 지난 안내를 불러오지 않음, null = 직접 쓴 글)
  const [pastTopic, setPastTopic] = useState<string | null | undefined>(undefined);
  const [uploadOpen, setUploadOpen] = useState(false);

  const loadPast = useCallback(() => {
    getPastTips(runId)
      .then((r) => { setPast(r.items); setPastWarn(r.warn); })
      .catch((e) => { setPast([]); setPastNote(`${TEXT.pastFailed} (${e instanceof Error ? e.message : ""})`); });
  }, [runId]);

  useEffect(() => {
    setPast(null);
    loadPast();
  }, [loadPast]);

  // 주제를 추가·고치기·지운 뒤 목록을 다시 읽는다 (기준 바뀐 날짜가 지난 팁 경고에도 쓰여서 지난 팁도 다시)
  async function reloadTopics(pick?: string) {
    const t = await getTopics(runId).catch(() => null);
    if (!t) return;
    setTopics(t.topics);
    setCategories(t.categories);
    if (pick !== undefined) {
      setTopicId(pick);
      const found = t.topics.find((x) => x.id === pick);
      if (found) setCategory(found.category);
    }
    loadPast();
  }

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
      setCategories(t.categories);
      const shown = t.topics.find((x) => x.id === (s.tip ? s.topic_id : t.suggested_id));
      if (shown) setCategory(shown.category);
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

  // [지난 팁 불러오기]에서 고르면 바로 글상자를 그 글로 바꾼다 (팁은 한 주에 한 주제)
  function pickPast(p: PastText | undefined) {
    if (!p || (warnLeave && !window.confirm(TEXT.pastOverwrite))) return;
    const t = topics.find((x) => x.id === p.topic_id);
    setTopicId(t ? t.id : "");
    if (t) setCategory(t.category);
    setDraft(null);
    setSuggested(false);
    setText(p.text);
    setPastTopic(p.topic_id);
    const when = p.from_mail ? TEXT.pastMail(p.mail_week, p.sent_on) : p.week_label.replace(/^\d+년\s*/, "");
    setPastNote(`${TEXT.pastPicked(when)}${p.basis_changed ? ` ${pastWarn}` : ""}`);
  }

  // 지난 팁 목록 한 줄: "주제 · 12월 1주차 · 12/05 보냄" / "주제 · 과거 메일 8월 1주차 (8/3)"
  function pastLine(p: PastText): string {
    const when = p.from_mail
      ? TEXT.pastMail(p.mail_week, p.sent_on)
      : `${p.week_label.replace(/^\d+년\s*/, "")} · ${TEXT.pastSent(p.sent_on)}`;
    const more = p.weeks > 1 ? ` · ${TEXT.pastWeeks(p.weeks)}` : "";
    const head = p.older ? `${TEXT.olderLine} · ` : "";
    const warn = p.basis_changed ? ` · ${pastWarn}` : "";
    return `${head}${p.title} · ${when}${more}${warn}`;
  }

  function removeTopic(t: TipTopic) {
    if (!window.confirm(TEXT.deleteConfirm(t.title))) return;
    void run(async () => {
      await deleteTipTopic(t.id);
      await reloadTopics("");
    });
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

  const shownTopics = category ? topics.filter((t) => t.category === category) : topics;
  const pastRows = past ?? [];
  const pastGroups = [...new Set(pastRows.map((p) => p.group))];
  const sameTopic = topic ? pastRows.filter((p) => p.topic_id === topic.id) : [];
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
      <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 8, flexWrap: "wrap" }}>
        <select value={category} aria-label={TEXT.category} onChange={(e) => {
          setCategory(e.target.value);
          const cur = topics.find((t) => t.id === topicId);
          if (cur && e.target.value && cur.category !== e.target.value) setTopicId("");
        }}>
          <option value="">{TEXT.allCategories}</option>
          {categories.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <select value={topicId} aria-label={TEXT.pick} onChange={(e) => {
          setTopicId(e.target.value);
          const t = topics.find((x) => x.id === e.target.value);
          if (t && !category) setCategory(t.category);
        }}>
          <option value="">{TEXT.pick}</option>
          {shownTopics.map((t) => <option key={t.id} value={t.id}>{label(t)}</option>)}
        </select>
        <button type="button" disabled={busy} onClick={() => setDialog("add")}>{TEXT.addTopic}</button>
        {topic && <button type="button" disabled={busy} onClick={() => setDialog(topic)}>{TEXT.editTopic}</button>}
        {topic?.custom && <button type="button" disabled={busy} onClick={() => removeTopic(topic)}>{TEXT.deleteTopic}</button>}
        <button type="button" disabled={busy || !topic} onClick={makeDraft}>{TEXT.draft}</button>
        <button type="button" className="primary" disabled={busy} onClick={() => setUploadOpen(true)}>{TEXT.upload}</button>
      </div>
      <div style={{ marginTop: 8 }}>
        {past && past.length === 0 ? (
          <span style={{ color: color.muted, fontSize: 13 }}>{TEXT.noPast}</span>
        ) : (
          <select value="" aria-label={TEXT.past} disabled={busy || !past}
            onChange={(e) => pickPast(pastRows.find((p) => p.key === e.target.value))} style={{ maxWidth: "100%" }}>
            <option value="" disabled>{TEXT.past}</option>
            {pastGroups.map((g) => (
              <optgroup key={g} label={g}>
                {pastRows.filter((p) => p.group === g).map((p) => <option key={p.key} value={p.key}>{pastLine(p)}</option>)}
              </optgroup>
            ))}
          </select>
        )}
      </div>
      {dialog && (
        <TipTopicDialog topic={dialog === "add" ? null : dialog} categories={categories}
          onClose={() => setDialog(null)}
          onSaved={(t) => { setDialog(null); void reloadTopics(t.id); }} />
      )}
      {uploadOpen && <TipUploadDialog runId={runId} onPut={putUpload} onClose={() => setUploadOpen(false)} />}
      {pastNote && <p style={{ margin: "8px 0 0", color: color.warning, fontSize: 13 }}>{pastNote}</p>}
      {topic && (
        <div style={{ color: color.muted, fontSize: 13, marginTop: 8 }}>
          {saved && (isIn(topic)
            ? <div style={{ color: color.success, fontWeight: 600 }}>{TEXT.thisIn}</div>
            : <div style={{ color: color.warning, fontWeight: 600 }}>{TEXT.thisOut}</div>)}
          {sameTopic.length > 0 && (
            <div style={{ color: color.text }}>
              {TEXT.sameTopic(sameTopic.length)} ·{" "}
              <button type="button" disabled={busy} onClick={() => pickPast(sameTopic[0])}>{TEXT.sameTopicLoad}</button>
            </div>
          )}
          {topic.basis_changed_on && <div style={{ color: color.warning }}>{TEXT.changedOn(topic.basis_changed_on)}</div>}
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
