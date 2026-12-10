"use client";
// B2-07 오늘의 팁 [+ 주제 추가]·[고치기] 창 (12/10 KHW 인수인계 ③).
// - 추가 주제: 제목(필수)·분야(있는 분야 고르기 또는 새로 쓰기)·설명(AI에게 주는 안내)·근거 링크(1개 이상 필수)
// - 기본 주제(tips.json): 칸은 보기만 하고 '기준이 바뀌었어요' 날짜만 넣는다
// 저장은 이 PC(data/b2_tip_topics.json)에 된다.
import { useState } from "react";
import { color } from "../../../components/ui/tokens";
import { addTipTopic, editTipTopic } from "../../../lib/api/b2/tips";
import type { TipTopic, TipTopicInput } from "../../../lib/types/b2";

const TEXT = {
  addTitle: "오늘의 팁 주제 추가",
  editTitle: "오늘의 팁 주제 고치기",
  baseNote: "기본 주제라 제목·분야·설명·근거는 고칠 수 없어요. 근거(법령·기준)가 바뀌었으면 아래 날짜만 넣어 주세요.",
  title: "제목 (필수)",
  category: "분야 (필수)",
  newCategory: "+ 새 분야 쓰기",
  newCategoryPh: "새 분야 이름",
  guide: "설명 (AI에게 주는 안내: 무엇을 알려 줄지)",
  links: "근거 링크 (한 줄에 하나, 1개 이상 필수)",
  linksPh: "국가법령정보센터 https://www.law.go.kr/법령/…",
  linksHint: "링크가 없는 팁은 근거 없는 팁으로 보고 메일에서 빠져요. 줄 앞에 '출처:'가 없으면 자동으로 붙어요.",
  changed: "기준이 바뀌었어요",
  changedHint: "이 날짜보다 먼저 쓴 지난 글에는 '⚠ 기준이 바뀌기 전 글 — 확인 필요'가 붙어요 (목록에서 숨기지는 않아요).",
  save: "저장",
  cancel: "닫기",
  saving: "저장하는 중…",
};

export function TipTopicDialog({ topic, categories, onSaved, onClose }: {
  topic: TipTopic | null; // null = 새로 추가
  categories: string[];
  onSaved: (t: TipTopic) => void;
  onClose: () => void;
}) {
  const locked = !!topic && !topic.custom;
  const [title, setTitle] = useState(topic?.title ?? "");
  const [category, setCategory] = useState(topic?.category ?? categories[0] ?? "");
  const [newCat, setNewCat] = useState(false);
  const [guide, setGuide] = useState(topic?.guide ?? "");
  const [links, setLinks] = useState(
    (topic?.basis ?? []).map((b) => b.replace(/^출처:\s*/, "")).join("\n"),
  );
  const [changedOn, setChangedOn] = useState(topic?.basis_changed_on ?? "");
  const [changed, setChanged] = useState(!!topic?.basis_changed_on);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    const body: TipTopicInput = {
      title,
      category,
      guide,
      links: links.split("\n").map((l) => l.trim()).filter(Boolean),
      basis_changed_on: changed && changedOn ? changedOn : null,
    };
    setBusy(true);
    setError(null);
    try {
      onSaved(topic ? await editTipTopic(topic.id, body) : await addTipTopic(body));
    } catch (e) {
      setError(e instanceof Error ? e.message : "실패");
    } finally {
      setBusy(false);
    }
  }

  const field = { display: "block", width: "100%", boxSizing: "border-box", marginTop: 4 } as const;
  const label = { display: "block", fontWeight: 600, marginTop: 12 } as const;
  return (
    <div role="dialog" aria-modal="true" aria-label={topic ? TEXT.editTitle : TEXT.addTitle}
      style={{ position: "fixed", inset: 0, background: "rgba(20,30,50,0.35)", zIndex: 50, display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div style={{ background: color.card, borderRadius: 10, boxShadow: color.shadow, width: "min(640px, 94vw)", maxHeight: "90vh", overflow: "auto", padding: 20, color: color.text }}>
        <h3 style={{ margin: "0 0 6px" }}>{topic ? TEXT.editTitle : TEXT.addTitle}</h3>
        {locked && <p style={{ margin: "0 0 6px", color: color.muted, fontSize: 13 }}>{TEXT.baseNote}</p>}

        <label style={label}>{TEXT.title}
          <input value={title} disabled={locked} onChange={(e) => setTitle(e.target.value)} style={field} />
        </label>

        <label style={label}>{TEXT.category}
          {newCat ? (
            <input value={category} autoFocus placeholder={TEXT.newCategoryPh} onChange={(e) => setCategory(e.target.value)} style={field} />
          ) : (
            <select value={category} disabled={locked} style={field} onChange={(e) => {
              if (e.target.value === "__new__") { setNewCat(true); setCategory(""); } else setCategory(e.target.value);
            }}>
              {categories.map((c) => <option key={c} value={c}>{c}</option>)}
              {!locked && <option value="__new__">{TEXT.newCategory}</option>}
            </select>
          )}
        </label>

        <label style={label}>{TEXT.guide}
          <textarea value={guide} disabled={locked} rows={3} onChange={(e) => setGuide(e.target.value)} style={field} />
        </label>

        <label style={label}>{TEXT.links}
          <textarea value={links} disabled={locked} rows={3} placeholder={TEXT.linksPh} onChange={(e) => setLinks(e.target.value)} style={field} />
        </label>
        {!locked && <div style={{ color: color.muted, fontSize: 12, marginTop: 2 }}>{TEXT.linksHint}</div>}

        <label style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 14, fontWeight: 600 }}>
          <input type="checkbox" checked={changed} onChange={(e) => setChanged(e.target.checked)} />
          {TEXT.changed}
          {changed && <input type="date" value={changedOn} onChange={(e) => setChangedOn(e.target.value)} />}
        </label>
        <div style={{ color: color.muted, fontSize: 12, marginTop: 2 }}>{TEXT.changedHint}</div>

        <div style={{ marginTop: 16 }}>
          <button type="button" className="primary" disabled={busy} onClick={() => void save()}>{TEXT.save}</button>{" "}
          <button type="button" disabled={busy} onClick={onClose}>{TEXT.cancel}</button>
          {busy && <span style={{ marginLeft: 8, color: color.muted }}>{TEXT.saving}</span>}
        </div>
        {error && <p style={{ color: color.danger, margin: "10px 0 0" }}>{error}</p>}
      </div>
    </div>
  );
}
