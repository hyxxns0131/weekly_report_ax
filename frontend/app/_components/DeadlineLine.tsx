"use client";
// 마감일과 공휴일 (C-06, 12/10 KHW). 이번 주 현황 마감 칸 맨 위 한 줄.
// 마감일 = 그 주 마지막 평일, 부적합일자 = 첫 평일 ~ 마감일 (서버 core/period.py가 계산, 화면은 계산하지 않음).
// 공휴일 달력(공공데이터포털)은 해 단위로 받는다. 경우별 문구:
//   받음 + 이번 주 공휴일 없음 / 받음·직접 넣음 + 공휴일 있음(무슨 날이라 당겼는지)
//   연결 실패 / 그해 자료 아직 없음 → 주황 글씨로 이유와 "직접 넣어 주세요"
// [공휴일 직접 넣기]는 늘 보인다(임시공휴일은 달력에 늦게 들어올 수 있어서). 넣거나 지우면 마감일이 바로 바뀐다.
// 마감 버튼은 막지 않는다. 마감일은 기본값일 뿐이다.
// 12-11 LSH: [마감일 바꾸기]로 그 주 월~금 중 하루를 직접 고른다(공휴일·마감한 주 제외).
//   고르면 수집 기간·부적합일자·다음 주 수집 시작이 같이 바뀐다(서버 core/period.py). [자동으로 되돌리기].
// 12/11 HS: [마감일·공휴일 바꾸기]는 카드 안에서 펼치지 않고 가운데 팝업으로 연다(바깥 누르기·Esc·닫기로 닫힘).
import { useCallback, useEffect, useState } from "react";
import { color } from "../../components/ui/tokens";
import { addHoliday, getDeadline, pickDeadline, removeHoliday } from "../../lib/api/core";
import type { Deadline, Holiday } from "../../lib/types/core";

const DAYS = ["일", "월", "화", "수", "목", "금", "토"];

function md(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${m}/${d}(${DAYS[new Date(y, m - 1, d).getDay()]})`;
}

const TEXT = {
  deadline: (d: string) => `마감일 ${d}`,
  pickedMark: "(직접 고름)",
  pickTitle: "마감일 바꾸기",
  pickLabel: "마감일 (이 주 월~금)",
  pick: "바꾸기",
  picking: "바꾸는 중…",
  unpick: (d: string) => `자동으로 되돌리기 (${d})`,
  pickHelp:
    "바꾸면 이 주 수집 기간·부적합일자와 다음 주 수집 시작일이 같이 바뀌어요. 이미 모은 글은 그대로 있어요. 마감한 주는 바꿀 수 없어요.",
  pickClosed: "마감한 주라서 마감일을 바꿀 수 없어요. 바꾸려면 마감을 먼저 풀어 주세요.",
  noHoliday: "이번 주 공휴일 없음",
  moved: (days: string) => `이번 주 공휴일: ${days} (마감일·부적합일자에 반영)`,
  manualMark: "(직접 넣음)",
  failed:
    "공휴일을 확인하지 못했어요. 공공데이터포털에 연결하지 못했어요(인터넷 연결 확인, 계속 안 되면 .env의 DATA_GO_KR_SERVICE_KEY 확인). 이번 주에 공휴일이 있으면 직접 넣어 주세요.",
  empty: (y: number) =>
    `${y}년 공휴일이 아직 공공데이터포털에 올라오지 않아 확인하지 못했어요. 이번 주에 공휴일이 있으면 직접 넣어 주세요.`,
  shown: (a: string, b: string) => `부적합일자 ${a}~${b}`,
  open: "마감일·공휴일 바꾸기",
  holidayTitle: "공휴일 직접 넣기",
  close: "닫기",
  dialogTitle: "마감일·공휴일 바꾸기",
  dateLabel: "날짜",
  nameLabel: "이름 (예: 임시공휴일)",
  add: "추가",
  adding: "넣는 중…",
  remove: "지우기",
  listTitle: "직접 넣은 공휴일",
  listEmpty: "아직 직접 넣은 공휴일이 없어요.",
  help: "넣으면 그 주 마감일·부적합일자·수집 기간이 바로 바뀌어요. 이미 마감한 주는 바뀌지 않아요. 달력에서 받은 공휴일은 여기서 지울 수 없어요.",
  loadFailed: "마감일을 불러오지 못했어요",
  failedAct: "바꾸지 못했어요",
};

function addDays(iso: string, n: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  const t = new Date(Date.UTC(y, m - 1, d + n));
  return t.toISOString().slice(0, 10);
}

/** 이 주 월요일·금요일 (날짜 고르기 칸 범위). 마감일이 든 주의 월~금 */
function weekRange(iso: string): [string, string] {
  const [y, m, d] = iso.split("-").map(Number);
  const dow = new Date(y, m - 1, d).getDay(); // 0 일 ~ 6 토
  const toMon = dow === 0 ? -6 : 1 - dow;
  const mon = addDays(iso, toMon);
  return [mon, addDays(mon, 4)];
}

function holidayText(list: Holiday[]): string {
  return list.map((h) => `${md(h.date)} ${h.name}${h.manual ? TEXT.manualMark : ""}`).join(", ");
}

export function DeadlineLine({ runId, onChanged }: { runId: number; onChanged: () => Promise<void> | void }) {
  const [info, setInfo] = useState<Deadline | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openForm, setOpenForm] = useState(false);
  const [day, setDay] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [pickDay, setPickDay] = useState("");

  const load = useCallback(() => {
    getDeadline(runId)
      .then((d) => {
        setInfo(d);
        setError(null);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : TEXT.loadFailed));
  }, [runId]);

  useEffect(load, [load]);

  // 팝업이 열려 있으면 Esc로 닫는다
  useEffect(() => {
    if (!openForm) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpenForm(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openForm]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      load();
      await onChanged(); // 마감일이 바뀌면 현황·마감 칸도 다시
    } catch (e) {
      setError(e instanceof Error ? e.message : TEXT.failedAct);
    } finally {
      setBusy(false);
    }
  }

  if (!info) {
    return error ? <p style={{ margin: "0 0 10px", color: color.danger, fontSize: 14 }}>{error}</p> : null;
  }

  const warn = info.calendar !== "ok";
  const status =
    info.week_holidays.length > 0
      ? TEXT.moved(holidayText(info.week_holidays))
      : info.calendar === "failed"
        ? TEXT.failed
        : info.calendar === "empty"
          ? TEXT.empty(info.calendar_year)
          : TEXT.noHoliday;
  // 공휴일이 있어도 달력을 못 받았으면 다른 날이 빠졌을 수 있어 주황 안내를 같이 보인다
  const extra =
    info.week_holidays.length > 0 && warn
      ? info.calendar === "failed"
        ? TEXT.failed
        : TEXT.empty(info.calendar_year)
      : null;

  return (
    <div style={{ margin: "0 0 14px", padding: "10px 14px", borderRadius: 12, background: color.frame, fontSize: 14 }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
        <strong>
          {TEXT.deadline(md(info.shown_end))}
          {info.picked && <span style={{ marginLeft: 4, fontWeight: 400, color: color.muted }}>{TEXT.pickedMark}</span>}
        </strong>
        <span style={{ color: color.muted }}>· {TEXT.shown(md(info.shown_start), md(info.shown_end))}</span>
        <span style={{ color: warn && !extra ? color.warning : color.muted }}>· {status}</span>
        <button type="button" onClick={() => setOpenForm(true)} style={{ marginLeft: "auto" }}>
          {TEXT.open}
        </button>
      </div>
      {extra && <div style={{ marginTop: 6, color: color.warning }}>{extra}</div>}
      {error && <div style={{ marginTop: 6, color: color.danger }}>{error}</div>}
      {openForm && (
        <div className="dl-backdrop" onClick={() => setOpenForm(false)}>
        <div
          className="dl-dialog"
          role="dialog"
          aria-modal="true"
          aria-label={TEXT.dialogTitle}
          onClick={(e) => e.stopPropagation()}
        >
          <div style={{ display: "flex", alignItems: "center", marginBottom: 14 }}>
            <h2 style={{ margin: 0, fontSize: 19 }}>{TEXT.dialogTitle}</h2>
            <button type="button" onClick={() => setOpenForm(false)} style={{ marginLeft: "auto" }}>
              {TEXT.close}
            </button>
          </div>
          {error && <div style={{ marginBottom: 10, color: color.danger }}>{error}</div>}
          <div style={{ fontWeight: 600, marginBottom: 6 }}>{TEXT.pickTitle}</div>
          {info.closed ? (
            <div style={{ color: color.muted }}>{TEXT.pickClosed}</div>
          ) : (
            <form
              style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "end" }}
              onSubmit={(e) => {
                e.preventDefault();
                if (!pickDay) return;
                void act(() => pickDeadline(runId, pickDay)).then(() => setPickDay(""));
              }}
            >
              <label style={{ display: "grid", gap: 4 }}>
                <span style={{ fontSize: 12, color: color.muted }}>{TEXT.pickLabel}</span>
                <input
                  type="date"
                  value={pickDay || info.shown_end}
                  min={weekRange(info.shown_end)[0]}
                  max={weekRange(info.shown_end)[1]}
                  onChange={(e) => setPickDay(e.target.value)}
                />
              </label>
              <button type="submit" className="primary" disabled={busy || !pickDay || pickDay === info.shown_end}>
                {busy ? TEXT.picking : TEXT.pick}
              </button>
              {info.picked && (
                <button type="button" disabled={busy} onClick={() => void act(() => pickDeadline(runId, null))}>
                  {TEXT.unpick(md(info.default_end))}
                </button>
              )}
            </form>
          )}
          <div style={{ marginTop: 6, marginBottom: 12, fontSize: 12, color: color.muted }}>{TEXT.pickHelp}</div>
          <div style={{ fontWeight: 600, marginBottom: 6 }}>{TEXT.holidayTitle}</div>
          <form
            style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "end" }}
            onSubmit={(e) => {
              e.preventDefault();
              if (!day) return;
              void act(() => addHoliday(day, name)).then(() => {
                setDay("");
                setName("");
              });
            }}
          >
            <label style={{ display: "grid", gap: 4 }}>
              <span style={{ fontSize: 12, color: color.muted }}>{TEXT.dateLabel}</span>
              <input type="date" value={day} onChange={(e) => setDay(e.target.value)} required />
            </label>
            <label style={{ display: "grid", gap: 4, flex: 1, minWidth: 160 }}>
              <span style={{ fontSize: 12, color: color.muted }}>{TEXT.nameLabel}</span>
              <input type="text" value={name} maxLength={30} onChange={(e) => setName(e.target.value)} />
            </label>
            <button type="submit" className="primary" disabled={busy || !day}>
              {busy ? TEXT.adding : TEXT.add}
            </button>
          </form>
          <div style={{ marginTop: 10, fontWeight: 600 }}>{TEXT.listTitle}</div>
          {info.manual_days.length === 0 ? (
            <div style={{ color: color.muted }}>{TEXT.listEmpty}</div>
          ) : (
            <ul style={{ margin: "4px 0 0", padding: 0, listStyle: "none", display: "grid", gap: 4 }}>
              {info.manual_days.map((h) => (
                <li key={h.date} style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <span>
                    {h.date.slice(0, 4)}년 {md(h.date)} {h.name}
                  </span>
                  <button type="button" disabled={busy} onClick={() => void act(() => removeHoliday(h.date))}>
                    {TEXT.remove}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div style={{ marginTop: 8, fontSize: 12, color: color.muted }}>{TEXT.help}</div>
        </div>
        </div>
      )}
    </div>
  );
}
