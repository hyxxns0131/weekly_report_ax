"use client";
// B2-01 메일 섹션 순서 (KHW). 상자를 눌러 바로 끌면 따라오고, 놓으면 그 자리로 들어간다.
// - 부적합 상자는 늘 맨 위 고정 (서버도 같은 규칙으로 고쳐 저장한다).
// - 번호는 메일에 실제로 들어가는 섹션만 1, 2, 3… (내용이 없는 섹션은 "빠짐").
// - [이번 주 빼기] (12/8 미팅): 부적합 말고는 내용이 있어도 이 주 메일(담당자용·고객사 모두)에서 뺄 수 있다.
// - [순서 저장]은 저장만 한다. 보고서는 화면 아래 [보고서 재조립]으로 조립한다(12/9 KHW). 라이브러리 없이 pointer 이벤트로 끈다.
import { useEffect, useRef, useState } from "react";
import type { CSSProperties, PointerEvent as ReactPointerEvent } from "react";
import { color } from "../../../components/ui/tokens";
import { getSectionOrder, setSectionOrder } from "../../../lib/api/b2/report";
import type { SectionId } from "../../../lib/types/b2";

const TEXT = {
  title: "메일 섹션 순서",
  help: "상자를 눌러 위아래로 끌면 순서가 바뀝니다. 부적합은 맨 위 고정이고, 번호는 메일에 들어가는 섹션만 순서대로 붙습니다. 이번 주에 보내지 않을 섹션은 [이번 주 빼기]를 눌러 주세요(이 주에만, 담당자용·고객사 메일 모두).",
  drop: "이번 주 빼기",
  dropTitle: "이번 주 메일(담당자용·고객사 모두)에서 이 섹션을 뺍니다. 다음 주에는 다시 들어가요.",
  emptyTitle: "내용이 없어 이미 메일에서 빠진 섹션이에요.",
  undrop: "다시 넣기",
  dropped: (n: number | undefined) => (n ? `이번 주 뺌 · ${n}건 있음` : "이번 주 뺌"),
  names: {
    unfit: "수입식품 부적합 내역",
    inspection: "통관단계 검사지시 안내",
    law: "주간 법령 개정 소식",
    tip: "주간 검역 정보 안내",
  } satisfies Record<SectionId, string>,
  fixed: "맨 위 고정",
  inMail: (n: number) => (n > 0 ? `메일에 들어감 · ${n}건` : "메일에 들어감"),
  emptyUnfit: "메일에 들어감 · 해당 없음",
  out: "내용 없어 메일에서 빠짐",
  outNum: "빠짐",
  notBuilt: "[보고서 조립]을 누르면 어느 섹션이 메일에 들어가는지 보여요.",
  save: "순서 저장",
  reset: "기본 순서로",
  changed: "순서·빼기가 바뀌었어요 · 저장 전",
  done: "저장했어요 · 아래 [보고서 조립](또는 [보고서 재조립])을 눌러야 미리보기·메일에 들어가요.",
  failed: "순서를 저장하지 못했어요",
  loadFailed: "저장된 순서를 불러오지 못했어요. 기본 순서로 보여 줍니다.",
};

const FIXED: SectionId = "unfit";
const DEFAULT_ORDER: SectionId[] = ["unfit", "inspection", "law", "tip"];
const THRESHOLD = 4; // 이만큼(px) 움직이면 끌기 시작 (그냥 클릭과 구분)

/** 부적합을 맨 앞에 두고 빠진 섹션은 기본 순서대로 뒤에 붙인다 (서버 section_order와 같은 규칙). */
function normalize(order: SectionId[]): SectionId[] {
  const seen = order.filter((id, i) => DEFAULT_ORDER.includes(id) && order.indexOf(id) === i);
  const full = [...seen, ...DEFAULT_ORDER.filter((id) => !seen.includes(id))];
  return [FIXED, ...full.filter((id) => id !== FIXED)];
}

/** 뺄 수 있는 섹션만, 기본 순서대로 (서버 dropped_sections와 같은 규칙). */
const cleanDropped = (d: SectionId[]): SectionId[] => DEFAULT_ORDER.filter((id) => id !== FIXED && d.includes(id));

const same = (a: SectionId[], b: SectionId[]) => a.length === b.length && a.every((x, i) => x === b[i]);

type Drag = { id: SectionId; x: number; y: number; dx: number; dy: number; width: number; slot: number };
type Press = { id: SectionId; startX: number; startY: number };

export function SectionOrderPanel({
  runId,
  counts,
  onSaved,
}: {
  runId: number;
  counts: Partial<Record<SectionId, number>> | null; // 보고서를 아직 조립하지 않았으면 null (모름)
  onSaved: () => void; // 저장했다 (부모가 '바뀐 내용 있음'을 표시하고 건수를 다시 읽는다)
}) {
  const [saved, setSaved] = useState<SectionId[]>(DEFAULT_ORDER);
  const [order, setOrder] = useState<SectionId[]>(DEFAULT_ORDER);
  const [savedDropped, setSavedDropped] = useState<SectionId[]>([]);
  const [dropped, setDropped] = useState<SectionId[]>([]);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [pressing, setPressing] = useState<SectionId | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const boxes = useRef(new Map<SectionId, HTMLDivElement>());
  const dragRef = useRef<Drag | null>(null);
  const pressRef = useRef<Press | null>(null);
  const orderRef = useRef(order);
  useEffect(() => {
    orderRef.current = order;
  }, [order]);

  useEffect(() => {
    getSectionOrder(runId)
      .then((r) => {
        const o = normalize(r.order);
        setSaved(o);
        setOrder(o);
        const d = cleanDropped(r.dropped ?? []);
        setSavedDropped(d);
        setDropped(d);
      })
      .catch(() => setNote(TEXT.loadFailed));
  }, [runId]);

  // 끄는 중이 아닌 상자(고정 제외)들의 가운데 높이로, 커서가 몇 번째 자리에 있는지 찾는다.
  function slotAt(clientY: number, dragId: SectionId): number {
    const others = orderRef.current.filter((id) => id !== FIXED && id !== dragId);
    for (let i = 0; i < others.length; i += 1) {
      const el = boxes.current.get(others[i]);
      if (!el) continue;
      const r = el.getBoundingClientRect();
      if (clientY < r.top + r.height / 2) return i;
    }
    return others.length;
  }

  function setDragBoth(d: Drag | null) {
    dragRef.current = d;
    setDrag(d);
  }

  function onMove(e: PointerEvent) {
    const press = pressRef.current;
    if (!press) return;
    const d = dragRef.current;
    if (!d) {
      if (Math.hypot(e.clientX - press.startX, e.clientY - press.startY) < THRESHOLD) return;
      const el = boxes.current.get(press.id);
      if (!el) return;
      const r = el.getBoundingClientRect();
      document.body.style.userSelect = "none";
      document.body.style.cursor = "grabbing";
      setDragBoth({
        id: press.id,
        x: e.clientX,
        y: e.clientY,
        dx: press.startX - r.left,
        dy: press.startY - r.top,
        width: r.width,
        slot: slotAt(e.clientY, press.id),
      });
      return;
    }
    setDragBoth({ ...d, x: e.clientX, y: e.clientY, slot: slotAt(e.clientY, d.id) });
  }

  function onUp() {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onUp);
    document.body.style.userSelect = "";
    document.body.style.cursor = "";
    const d = dragRef.current;
    pressRef.current = null;
    setPressing(null);
    setDragBoth(null);
    if (!d) return; // 끌지 않고 뗐으면 그냥 클릭
    const others = orderRef.current.filter((id) => id !== FIXED && id !== d.id);
    others.splice(d.slot, 0, d.id);
    setOrder([FIXED, ...others]);
    setNote(null);
  }

  function onDown(e: ReactPointerEvent<HTMLDivElement>, id: SectionId) {
    if (busy || e.button !== 0) return;
    e.preventDefault();
    pressRef.current = { id, startX: e.clientX, startY: e.clientY };
    setPressing(id);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
  }

  async function save() {
    setBusy(true);
    setNote(null);
    try {
      const r = await setSectionOrder(runId, order, dropped);
      const o = normalize(r.order);
      setSaved(o);
      setOrder(o);
      const d = cleanDropped(r.dropped ?? []);
      setSavedDropped(d);
      setDropped(d);
      onSaved();
      setNote(TEXT.done);
    } catch (e) {
      setNote(`${TEXT.failed}: ${e instanceof Error ? e.message : ""}`);
    } finally {
      setBusy(false);
    }
  }

  function toggleDrop(id: SectionId) {
    setDropped((d) => cleanDropped(d.includes(id) ? d.filter((x) => x !== id) : [...d, id]));
    setNote(null);
  }

  const empty = (id: SectionId) => counts !== null && counts[id] === undefined;

  // 메일에 들어가는 섹션만 번호를 매긴다 (뺀 섹션 제외, 건수를 모르면 들어가는 것으로 본다).
  const inMail = (id: SectionId) => !dropped.includes(id) && (counts === null || counts[id] !== undefined);
  const numbers = new Map<SectionId, number>();
  order.filter(inMail).forEach((id, i) => numbers.set(id, i + 1));

  function chip(id: SectionId) {
    if (dropped.includes(id)) {
      return <span style={{ ...chipStyle, color: color.warning, borderColor: "#f3d19c", background: "#fff8eb" }}>{TEXT.dropped(counts?.[id])}</span>;
    }
    if (counts === null) return null;
    const n = counts[id];
    if (n === undefined) return <span style={{ ...chipStyle, color: color.muted, background: "#f3f4f6" }}>{TEXT.out}</span>;
    const label = id === FIXED && n === 0 ? TEXT.emptyUnfit : TEXT.inMail(n);
    return <span style={{ ...chipStyle, color: color.success, borderColor: "#bfe3c9", background: "#effaf2" }}>{label}</span>;
  }

  function box(id: SectionId) {
    const fixed = id === FIXED;
    const on = inMail(id);
    const num = numbers.get(id);
    const dragging = drag?.id === id;
    const style: CSSProperties = {
      ...boxStyle,
      cursor: fixed ? "default" : "grab",
      background: on ? "#fff" : "#f8fafc",
      touchAction: fixed ? "auto" : "none",
      ...(pressing === id && !dragging ? { transform: "scale(.985)", boxShadow: `0 0 0 3px ${color.primarySoft}` } : {}),
      ...(dragging && drag
        ? {
            position: "fixed",
            zIndex: 50,
            left: drag.x - drag.dx,
            top: drag.y - drag.dy,
            width: drag.width,
            pointerEvents: "none",
            cursor: "grabbing",
            boxShadow: "0 12px 28px rgba(15, 35, 70, .18)",
            transform: "rotate(-.6deg)",
          }
        : {}),
    };
    return (
      <div
        key={id}
        ref={(el) => {
          if (el) boxes.current.set(id, el);
          else boxes.current.delete(id);
        }}
        style={style}
        onPointerDown={fixed ? undefined : (e) => onDown(e, id)}
      >
        <span
          style={{
            ...numStyle,
            background: on ? color.primary : "#e5e7eb",
            color: on ? "#fff" : color.muted,
            fontSize: on ? 14 : 11,
          }}
        >
          {num ?? TEXT.outNum}
        </span>
        <span style={{ fontSize: fixed ? 13 : 18, color: fixed ? color.muted : "#a3b1c6", lineHeight: "30px", letterSpacing: fixed ? 0 : -2 }}>
          {fixed ? "🔒" : "⋮⋮"}
        </span>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center", flex: 1 }}>
          <span style={{ fontWeight: 600, lineHeight: "30px", color: on ? color.text : color.muted, textDecoration: on ? "none" : "line-through" }}>
            {TEXT.names[id]}
          </span>
          {fixed && <span style={{ ...chipStyle, color: color.primary, borderColor: "#c7dcf7", background: color.primarySoft }}>{TEXT.fixed}</span>}
          {chip(id)}
        </div>
        {!fixed && (
          <button
            type="button"
            // 내용이 없어 이미 빠진 섹션은 뺄 것이 없다 (뺀 상태면 [다시 넣기]는 눌린다)
            disabled={busy || (empty(id) && !dropped.includes(id))}
            title={dropped.includes(id) ? undefined : empty(id) ? TEXT.emptyTitle : TEXT.dropTitle}
            onPointerDown={(e) => e.stopPropagation()} // 버튼을 눌러도 상자 끌기가 시작되지 않게
            onClick={() => toggleDrop(id)}
            style={{ fontSize: 12, padding: "3px 10px", alignSelf: "center", cursor: "pointer" }}
          >
            {dropped.includes(id) ? TEXT.undrop : TEXT.drop}
          </button>
        )}
      </div>
    );
  }

  // 끄는 중이면 남은 상자 사이에 점선 자리(slot)를 끼워 보여 준다. 끄는 상자는 fixed로 커서를 따라간다.
  const rest = order.filter((id) => id !== FIXED && id !== drag?.id);
  const rows: (SectionId | "slot")[] = [...rest];
  if (drag) rows.splice(drag.slot, 0, "slot");
  const changed = !same(order, saved) || !same(dropped, savedDropped);

  return (
    <section style={{ border: `1px solid ${color.border}`, borderRadius: 12, padding: 16, marginBottom: 16, background: "#fff" }}>
      <h3 style={{ margin: "0 0 4px", fontSize: 16 }}>{TEXT.title}</h3>
      <p style={{ margin: "0 0 12px", color: color.muted, fontSize: 13 }}>{TEXT.help}</p>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        {box(FIXED)}
        {rows.map((r) =>
          r === "slot" ? (
            <div key="slot" style={{ ...slotStyle, height: boxes.current.get(drag?.id ?? FIXED)?.offsetHeight ?? 52 }} />
          ) : (
            box(r)
          ),
        )}
        {drag && box(drag.id)}
      </div>
      {counts === null && <p style={{ margin: "10px 0 0", color: color.muted, fontSize: 13 }}>{TEXT.notBuilt}</p>}
      <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 12 }}>
        <button type="button" className="primary" disabled={busy || !changed} onClick={() => void save()}>
          {TEXT.save}
        </button>
        <button type="button" disabled={busy || same(order, DEFAULT_ORDER)} onClick={() => { setOrder(DEFAULT_ORDER); setNote(null); }}>
          {TEXT.reset}
        </button>
        {changed && <span style={{ color: color.warning, fontSize: 13 }}>{TEXT.changed}</span>}
        {note && !changed && <span style={{ color: color.muted, fontSize: 13 }}>{note}</span>}
      </div>
    </section>
  );
}

const boxStyle: CSSProperties = {
  display: "flex",
  gap: 10,
  alignItems: "flex-start",
  border: `1px solid ${color.border}`,
  borderRadius: 12,
  padding: "10px 12px",
  userSelect: "none",
  transition: "transform .12s ease, box-shadow .12s ease",
};
const numStyle: CSSProperties = {
  flex: "0 0 30px",
  height: 30,
  borderRadius: 999,
  display: "grid",
  placeItems: "center",
  fontWeight: 700,
};
const chipStyle: CSSProperties = {
  fontSize: 12,
  padding: "2px 8px",
  borderRadius: 999,
  // borderColor만 바꿔 쓰므로 border 한 줄로 쓰지 않고 나눠 둔다 (React 경고 방지)
  borderWidth: 1,
  borderStyle: "solid",
  borderColor: color.border,
};
const slotStyle: CSSProperties = {
  border: `2px dashed ${color.primary}`,
  borderRadius: 12,
  background: color.primarySoft,
};
