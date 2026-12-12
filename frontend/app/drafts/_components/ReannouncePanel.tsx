"use client";
// B2-01 법령 섹션 법령 재안내 글 (KHW). 오늘의 팁(검역 정보 섹션) 칸과 같은 모양으로 보고서 위에 둔다.
// - 새 개정이 없는 주: 법령 섹션에 재안내 글만 들어간다.
// - 새 개정이 있는 주: 개정 목록 아래에 후순위로 붙는다 ("이전에 안내드린 개정 사항도 다시 안내드립니다").
// - 저장·빼기는 저장만 한다. 보고서는 화면 아래 [보고서 조립]·[보고서 재조립]으로 조립한다 (12/9 KHW).
// - [재안내할 법령 고르기]: b1 재안내 후보(#165, 12/11) = 예전에 안내한 법령(마감한 주에 나간 법령 + 과거 메일) 중
//   시행일이 마감일 기준 앞뒤 6개월 안. 순서는 b1이 정한다(곧 시행 가까운 순 → 이미 시행 최근 순).
//   목록에는 [곧 시행]·[이미 시행]·[시행일 확인 필요]와 마지막 안내 주차·안내 종류(새 법령·재안내·과거 메일)를 붙인다.
//   고르면 과거 메일 모양 글(# 「법령명」 → 1. 대상 제품 → 2. 조건 및 방법 → # 요약)이 글상자에 들어간다.
//   원문 링크는 # 제목 글자에 걸린다: "# [「법령명」 …](주소)" (12/8 미팅, 따로 "출처:" 줄 없음).
//   조문 원문은 [원문 보기]로 화면에서만 보고 메일에는 넣지 않는다 (과거 메일에 원문 없음, 12/4 KHW).
// - 12/10 KHW (SAMC 답 3번 = 새 법령이 있어도 재안내는 막지 않음, 새 법령이 먼저):
//   재안내는 선택이라 새 개정이 있든 없든 늘 접어 둔다(오늘의 팁 칸과 같게). 넣고 싶을 때 펼쳐서 넣는다.
//   (12/8엔 새 개정이 없는 주만 펼쳐 뒀었다.)
import { useEffect, useState } from "react";
import { Badge } from "../../../components/ui/Badge";
import { color, type Tone } from "../../../components/ui/tokens";
import { getPastReannounce, getReannounce, getReannounceOptions, setReannounce } from "../../../lib/api/b2/report";
import type { PastText, ReannounceOption } from "../../../lib/types/b2";
import { pastLabel } from "./pastLabel";

const TEXT = {
  title: "법령 재안내",
  dates: (p: string, e: string) => ` · 공포·고시 ${p} · 시행 ${e}`,
  noDate: "확인 필요",
  help:
    "지난 개정을 다시 알리고 싶을 때 씁니다. 새 개정이 없는 주에는 법령 섹션에 이 글만, 새 개정이 있는 주에는 개정 목록 아래에 붙습니다. 맨 앞 안내 문장은 보고서가 붙여 줍니다(고른 법령이 있으면 \"…이전에 안내드린 「법령명」의 개정사항에 대하여 재안내드립니다.\", 직접 쓴 글뿐이면 \"…중요한 내용을 재안내드립니다.\"). 아래에서 법령을 고르면 글이 채워지고, 1. 대상 제품·2. 조건 및 방법은 원문을 보고 직접 채워 주세요. # 요약 줄은 형광펜(==…==)이 기본이라 필요 없으면 지워 주세요.",
  placeholder:
    "예)\n# [「○○ 고시」 일부개정 (제2026-00호 · 공포·고시 2026.00.00. · 시행 2026.00.00.)](https://…)\n1. 대상 제품: …\n2. 조건 및 방법: …\n# 요약 : 기존에는 … 이번 개정으로 … 하셔야 합니다.",
  pick: "재안내할 법령 고르기",
  // 지난 재안내 불러오기 (12/8 미팅 "지난 안내는 기간 제한 없이 다시 쓰기", 12/9 KHW)
  past: "지난 재안내 불러오기",
  noPast: "예전 주에 저장한 재안내 글이 아직 없어요. 재안내 글을 [저장]하면 다음 주부터 여기서 다시 고를 수 있어요.",
  pastFailed: "지난 재안내 글을 불러오지 못했어요",
  pastPicked: (week: string) =>
    `${week}에 쓴 재안내 글을 글상자 아래에 넣었어요. 시행일·대상 제품이 지금도 맞는지 확인하고 [저장]을 눌러 주세요.`,
  // 고르기는 글상자에만 넣는다. 보고서에는 [저장]을 눌러야 들어간다 (12/4 KHW: "이미 넣음"이 헷갈림)
  pickedSaved: "(저장됨)",
  pickedDraft: "(글상자에 있음 · 반영 전)",
  savedTag: "저장됨",
  draftTag: "반영 전",
  noOptions:
    "이번 주에 다시 알릴 법령이 없어요. 예전에 안내한 법령(마감한 주에 메일로 나간 법령, 과거 메일) 중 시행일이 마감일 기준 앞뒤 6개월 안인 법령이 여기에 나와요. (이번 주 새로 공포·고시된 법령은 새 개정으로 메일에 들어가서 재안내 대상이 아니에요.) 직접 써도 됩니다.",
  // 고르기 목록 한 줄에 붙이는 후보 정보 (b1 #165, 12/11)
  lastAnnounced: (week: string, how: string | null | undefined) =>
    ` · 마지막 안내 ${week.replace(/^\d+년\s*/, "")}${how ? ` (${how})` : ""}`,
  optionsFailed: "재안내할 법령 목록을 불러오지 못했어요. 직접 써도 됩니다",
  inText: "이 글에 들어간 법령",
  showArticles: "원문 보기",
  hideArticles: "원문 닫기",
  noArticles: "원문 없음",
  articlesNote: "원문은 화면에서만 보여요. 메일에는 들어가지 않아요.",
  aiUsed: "AI 요약 · 확인 필요",
  aiUsedTitle: "담당자가 확인한 요지가 없어 AI 발췌를 넣었어요. 원문과 맞춰 본 뒤 \"# 요약\"을 고쳐 주세요.",
  stale: "이번 주 재안내 후보에 없는 법령 글이 남아 있어요. 시행일 앞뒤 6개월이 지났거나 시행일이 바뀌었는지 확인하고, 뺄 법령은 [이 법령 글 빼기]를 눌러 주세요.",
  staleBadge: (n: number) => `후보에 없는 법령 ${n}건`,
  staleNote: "메일 초안을 이미 만들었다면, 빼고 난 뒤 초안을 다시 만들거나 초안에서도 직접 지워 주세요.",
  dropOne: "이 법령 글 빼기",
  dropped: "그 법령 글을 빼고 저장했어요 · 아래 [보고서 조립](또는 [보고서 재조립])을 눌러야 미리보기·메일에 들어가요.",
  checkLeft: "글에 \"확인 필요\"가 남아 있어요. 1. 대상 제품·2. 조건 및 방법 등을 원문을 보고 채워 주세요.",
  hasNewLaw: "이번 주는 새로 시행된 개정이 있어요. 재안내 글은 개정 목록 아래에 후순위로 붙어요.",
  // 제목 줄 안내 (12/8): 펼치기 전에도 이번 주에 재안내가 필요한지 보이게
  hintNoNew: (n: number) => (n ? `이번 주 새 개정 없음 · 재안내할 법령 ${n}건 고를 수 있어요` : "이번 주 새 개정 없음"),
  hintNew: "이번 주 새 개정 있음 · 넣고 싶으면 펼쳐서 같이 넣을 수 있어요",
  save: "저장",
  clear: "재안내 전체 빼기",
  saved: "저장됨 · 보고서를 조립하면 '주간 법령 개정 소식'에 들어가요",
  savedUnused: "저장됨 · 보고서를 조립하면 '주간 법령 개정 소식'의 새 개정 목록 아래에 들어가요",
  unsaved: "저장하지 않은 수정이 있습니다",
  droppedOut: "저장됨 · 이번 주 뺀 섹션이라 메일에 안 들어가요 · 넣으려면 위 '메일 섹션 순서'에서 [다시 넣기]",
  done: "저장했어요 · 아래 [보고서 조립](또는 [보고서 재조립])을 눌러야 미리보기·메일에 들어가요.",
  removed: "재안내 글을 뺐어요 · 아래 [보고서 조립](또는 [보고서 재조립])을 눌러야 미리보기·메일에 들어가요.",
  failed: "저장하지 못했어요",
  loadFailed:
    "저장된 재안내 글을 불러오지 못했어요. 이미 저장한 글이 있을 수 있으니, 새로 쓰기 전에 화면을 새로 고쳐 주세요.",
};

export function ReannouncePanel({
  runId,
  hasNewLaw,
  droppedThisWeek,
  onSaved,
}: {
  runId: number;
  hasNewLaw: boolean | null; // 보고서를 아직 조립하지 않았으면 null (모름)
  droppedThisWeek: boolean; // 메일 섹션 순서에서 '주간 법령 개정 소식'을 이번 주 뺐으면 true
  onSaved: () => void; // 저장했다 (부모가 '바뀐 내용 있음'을 표시한다)
}) {
  const [saved, setSaved] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [options, setOptions] = useState<ReannounceOption[] | null>(null); // null = 불러오는 중·실패
  const [optError, setOptError] = useState<string | null>(null);
  const [openArticles, setOpenArticles] = useState<string | null>(null); // 원문을 펼친 법령 id
  const [open, setOpen] = useState(false);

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

  const [past, setPast] = useState<PastText[] | null>(null); // null = 불러오는 중
  const [pastError, setPastError] = useState<string | null>(null);
  useEffect(() => {
    setPast(null);
    setPastError(null);
    getPastReannounce(runId)
      .then(setPast)
      .catch((e) => setPastError(e instanceof Error ? e.message : ""));
  }, [runId]);

  useEffect(() => {
    setOptions(null);
    setOptError(null);
    getReannounceOptions(runId)
      .then(setOptions)
      .catch((e) => setOptError(e instanceof Error ? e.message : ""));
  }, [runId]);

  // 글상자에 들어 있는 법령 = 그 법령 글의 첫 줄(# 「법령명」 …)이 글에 있는 것 (저장 뒤 다시 열어도 알아본다)
  const head = (o: ReannounceOption) => o.text.split("\n")[0];
  // 비교는 headKey로: 날짜 모양(#101 전 "2026-11-27")과 제목 링크(12/8 전 글에는 없음)를 맞춘다
  const hasHead = (body: string, line: string) => body.split("\n").some((l) => headKey(l) === headKey(line));
  const inText = (options ?? []).filter((o) => hasHead(text, head(o)));
  // 저장된 글에도 있는지
  const isSaved = (o: ReannounceOption) => !!saved && hasHead(saved, head(o));

  // 허용 목록에 없는 법령 글(LSH가 [재안내 취소]를 눌렀거나 직접 쓴 글): 고르기 글 첫 줄 모양으로 알아본다.
  // 목록을 못 불러왔으면(optError) 판단하지 않는다.
  // 지난 재안내 글로 불러온 법령도 담당자가 직접 고른 것이라 '허용 취소'로 세지 않는다 (12/9)
  const pastHeads = (past ?? []).flatMap((p) => p.text.split("\n").map((l) => l.trim()).filter(isLawHead));
  const heads = new Set([...(options ?? []).map((o) => headKey(head(o))), ...pastHeads.map(headKey)]);
  const stale = options ? text.split("\n").map((l) => l.trim()).filter((l) => isLawHead(l) && !heads.has(headKey(l))) : [];

  // 그 법령 묶음(첫 줄 ~ 다음 법령 첫 줄 앞)만 지우고 바로 저장한다 (버튼 한 번, 12/4 KHW)
  async function dropOne(line: string) {
    const next = removeLawBlock(text, line);
    setText(next);
    // 아직 저장하지 않은 법령이면 글상자에서만 지운다 (다른 저장 전 수정까지 저장하지 않게)
    if (!saved || !hasHead(saved, line)) {
      setNote(null);
      return;
    }
    await save(next.trim() ? next.trim() : null);
    setNote((n) => (n === TEXT.done || n === TEXT.removed ? TEXT.dropped : n));
  }

  function pick(id: string) {
    const o = options?.find((x) => x.law_id === id);
    if (!o) return;
    setText((old) => (old.trim() ? `${old.trimEnd()}\n\n${o.text}` : o.text));
    setNote(null);
  }

  function pickPast(i: number) {
    const p = past?.[i];
    if (!p) return;
    setText((old) => (old.trim() ? `${old.trimEnd()}\n\n${p.text}` : p.text));
    setNote(TEXT.pastPicked(p.week_label.replace(/^\d+년\s*/, "")));
  }

  const dirty = text.trim() !== (saved ?? "");

  async function save(value: string | null) {
    setBusy(true);
    setNote(null);
    try {
      await setReannounce(runId, value);
      setSaved(value);
      setLoadError(null);
      if (value === null) setText("");
      onSaved();
      setNote(value === null ? TEXT.removed : TEXT.done);
    } catch (e) {
      setNote(`${TEXT.failed}: ${e instanceof Error ? e.message : ""}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <details
      open={open}
      onToggle={(e) => setOpen(e.currentTarget.open)}
      style={{ marginBottom: 16, background: color.surface, border: `1px solid ${color.border}`, padding: 8 }}
    >
      <summary>
        {TEXT.title}{" "}
        {hasNewLaw !== null && (
          <span style={{ color: color.muted, fontSize: 13, marginRight: 6 }}>
            {hasNewLaw ? TEXT.hintNew : TEXT.hintNoNew(options?.length ?? 0)}
          </span>
        )}
        {saved && !dirty && (droppedThisWeek
          ? <Badge tone="warning">{TEXT.droppedOut}</Badge>
          : <Badge tone="success">{hasNewLaw ? TEXT.savedUnused : TEXT.saved}</Badge>)}
        {dirty && <Badge tone="warning">{TEXT.unsaved}</Badge>}{" "}
        {stale.length > 0 && <Badge tone="danger">{TEXT.staleBadge(stale.length)}</Badge>}
      </summary>
      <p style={{ margin: "8px 0", color: color.muted, fontSize: 13 }}>{TEXT.help}</p>
      {loadError !== null && (
        <p role="alert" style={{ margin: "0 0 8px", color: color.danger, fontSize: 13 }}>
          {TEXT.loadFailed}{loadError && ` (${loadError})`}
        </p>
      )}
      {hasNewLaw && <p style={{ margin: "0 0 8px", color: color.muted, fontSize: 13 }}>{TEXT.hasNewLaw}</p>}
      {optError !== null ? (
        <p role="alert" style={{ margin: "0 0 8px", color: color.danger, fontSize: 13 }}>
          {TEXT.optionsFailed}{optError && ` (${optError})`}
        </p>
      ) : options && options.length === 0 ? (
        <p style={{ margin: "0 0 8px", color: color.muted, fontSize: 13 }}>{TEXT.noOptions}</p>
      ) : options ? (
        <select value="" aria-label={TEXT.pick} disabled={busy} onChange={(e) => pick(e.target.value)}
          style={{ marginBottom: 8, maxWidth: "100%" }}>
          <option value="" disabled>{TEXT.pick}</option>
          {options.map((o) => (
            <option key={o.law_id} value={o.law_id} disabled={inText.includes(o)}>
              {o.when ? `[${o.when}] ` : ""}{label(o)}{lastLabel(o)}
              {inText.includes(o) ? ` ${isSaved(o) ? TEXT.pickedSaved : TEXT.pickedDraft}` : ""}
            </option>
          ))}
        </select>
      ) : null}
      {pastError !== null ? (
        <p role="alert" style={{ margin: "0 0 8px", color: color.danger, fontSize: 13 }}>
          {TEXT.pastFailed}{pastError && ` (${pastError})`}
        </p>
      ) : past && past.length === 0 ? (
        <p style={{ margin: "0 0 8px", color: color.muted, fontSize: 13 }}>{TEXT.noPast}</p>
      ) : past ? (
        <select value="" aria-label={TEXT.past} disabled={busy} onChange={(e) => pickPast(Number(e.target.value))}
          style={{ display: "block", marginBottom: 8, maxWidth: "100%" }}>
          <option value="" disabled>{TEXT.past}</option>
          {past.map((p, i) => <option key={p.run_id} value={i}>{pastLabel(p)}</option>)}
        </select>
      ) : null}
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={7}
        placeholder={TEXT.placeholder}
        style={{ display: "block", width: "100%", boxSizing: "border-box", marginBottom: 8 }}
      />
      {inText.length > 0 && (
        <div style={{ margin: "0 0 8px", fontSize: 13 }}>
          <div style={{ color: color.muted, marginBottom: 4 }}>{TEXT.inText}</div>
          {inText.map((o) => (
            <div key={o.law_id} style={{ marginBottom: 4 }}>
              {o.when && <><Badge tone={whenTone(o.when)}>{o.when}</Badge>{" "}</>}
              {label(o)}
              {lastLabel(o) && <span style={{ color: color.muted }}>{lastLabel(o)}</span>}{" "}
              {isSaved(o) ? <Badge tone="success">{TEXT.savedTag}</Badge> : <Badge tone="warning">{TEXT.draftTag}</Badge>}{" "}
              {o.ai_used && <span title={TEXT.aiUsedTitle}><Badge tone="warning">{TEXT.aiUsed}</Badge></span>}{" "}
              <button type="button" disabled={!o.articles}
                onClick={() => setOpenArticles(openArticles === o.law_id ? null : o.law_id)}>
                {!o.articles ? TEXT.noArticles : openArticles === o.law_id ? TEXT.hideArticles : TEXT.showArticles}
              </button>{" "}
              {/* 여러 법령 중 하나만 뺄 때: 그 법령 글만 지우고 바로 저장 (12/4 KHW) */}
              <button type="button" disabled={busy} onClick={() => dropOne(head(o))}>{TEXT.dropOne}</button>
              {openArticles === o.law_id && o.articles && (
                <div style={{ marginTop: 4 }}>
                  <div style={{ color: color.muted }}>{TEXT.articlesNote}</div>
                  <pre style={{ whiteSpace: "pre-wrap", maxHeight: 240, overflow: "auto", margin: "4px 0 0", padding: 8,
                    border: `1px solid ${color.border}`, background: color.frame, fontFamily: "inherit", fontSize: 12 }}>
                    {o.articles}
                  </pre>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      {stale.length > 0 && (
        <div role="alert" style={{ margin: "0 0 8px", padding: 8, fontSize: 13, color: color.danger,
          border: `1px solid ${color.danger}55`, background: "#fdecea" }}>
          <div>⚠ {TEXT.stale}</div>
          {stale.map((l) => (
            <div key={l} style={{ margin: "4px 0 0 12px", color: color.text }}>
              {l.replace(/^#\s*/, "")}{" "}
              <button type="button" disabled={busy} onClick={() => dropOne(l)}>{TEXT.dropOne}</button>
            </div>
          ))}
          <div style={{ marginTop: 4, color: color.muted }}>{TEXT.staleNote}</div>
        </div>
      )}
      {text.includes("확인 필요") && (
        <p role="status" style={{ margin: "0 0 8px", color: color.warning, fontSize: 13 }}>{TEXT.checkLeft}</p>
      )}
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

// 고르기 글 첫 줄 모양: "# 「법령명」 … (… · 공포·고시 … · 시행 …)", 12/8부터 "# [「법령명」 …](주소)"
const isLawHead = (line: string) => /^#\s*\[?「[^」]+」.*공포·고시 .*시행 /.test(line);

// "2026-11-27" → "2026.11.27." (메일 날짜 모양, 백엔드 section2_law.same_day와 같게)
const sameDay = (s: string) => s.replace(/(\d{4})-(\d{2})-(\d{2})/g, "$1.$2.$3.");

// 제목 링크 "[글자](주소)"를 벗긴다 (백엔드 section1_unfit.unlink와 같게)
const unlink = (s: string) =>
  s.replace(/\[((?:[^[\]\n]|\[[^[\]\n]*\])+)\]\(https?:\/\/[^\s<>"'()]+\)/g, "$1").replace(" (출처 확인 필요)", "");

// 법령 첫 줄 비교 열쇠 (백엔드 section2_law.head_key와 같게)
const headKey = (line: string) => sameDay(unlink(line.trim()));

/** 글에서 그 법령 묶음(첫 줄부터 다음 법령 첫 줄 앞까지, 앞뒤 빈 줄 포함)만 지운다. */
function removeLawBlock(text: string, head: string): string {
  const lines = text.split("\n");
  const at = lines.findIndex((l) => headKey(l) === headKey(head));
  if (at < 0) return text;
  let end = at + 1;
  while (end < lines.length && !isLawHead(lines[end].trim())) end += 1;
  let start = at;
  while (start > 0 && lines[start - 1].trim() === "") start -= 1;
  return [...lines.slice(0, start), ...lines.slice(end)].join("\n").trim();
}

/** "2026-12-03" → "12/3". 없으면 "확인 필요". */
function md(d: string | null | undefined): string {
  const m = d?.match(/^\d{4}-(\d{2})-(\d{2})/);
  return m ? `${Number(m[1])}/${Number(m[2])}` : TEXT.noDate;
}

/** 고르기 목록 이름 뒤에 붙이는 날짜 (12/10, 미팅 12/8: 법령마다 공포·고시일·시행일). */
const dates = (o: ReannounceOption): string => TEXT.dates(md(o.promulgated_at), md(o.effective_at));

/** b1 이름 끝의 "(시행 …)"은 빼고 공포·고시일·시행일을 함께 붙인다 (같은 날짜가 두 번 보이지 않게). */
const label = (o: ReannounceOption): string => o.title.replace(/\s*\(시행 [^)]*\)\s*$/, "") + dates(o);

/** " · 마지막 안내 11월 4주차 (과거 메일)". b1이 안내 기록을 주지 않으면 빈 글자. */
const lastLabel = (o: ReannounceOption): string =>
  o.last_announced ? TEXT.lastAnnounced(o.last_announced, o.how) : "";

/** 시행 상태 배지 색: 곧 시행은 눈에 띄게, 시행일을 모르면 확인 필요 색, 이미 시행은 흐리게. */
function whenTone(when: string): Tone {
  if (when === "곧 시행") return "info";
  if (when === "이미 시행") return "muted";
  return "warning";
}
