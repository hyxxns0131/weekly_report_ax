// 사람이 확인할 일 (C-06, KHS). 한 줄을 누르면 그 단계로 바로 간다 (DESIGN.md 3-1).
// 12/6: 메일 할 일은 어느 메일인지 이름표로 보여 주고, 이름표를 누르면 그 메일을 골라 둔 채로 연다.
import Link from "next/link";
import { GROUPS } from "../../components/ui/steps";
import { color } from "../../components/ui/tokens";
import type { RunMail, Todo } from "../../lib/types/core";

const TEXT = {
  title: "사람이 확인할 일",
  none: "이번 주 확인할 일이 모두 끝났어요.",
  staff: "담당자용 요약",
  customer: (name: string) => `${name} 안내`,
  warnings: (n: number) => `경고 ${n}`,
};

function mailName(m: RunMail, names: Record<string, string>): string {
  if (m.kind === "staff_summary") return TEXT.staff;
  const id = m.customer_id ?? "";
  return TEXT.customer(names[id] ?? id);
}

/** 그 메일을 골라 둔 채로 여는 주소: 할 일 주소(/drafts/?step=…)에 draft=id를 붙인다 */
function mailHref(todoHref: string, id: number): string {
  return `${todoHref}${todoHref.includes("?") ? "&" : "?"}draft=${id}`;
}

const TAG: Record<Todo["group"], { fg: string; bg: string }> = {
  b1: { fg: color.info, bg: color.primarySoft },
  b2: { fg: color.success, bg: "#e8f5ec" },
};

export function TodoList({ todos, names }: { todos: Todo[]; names: Record<string, string> }) {
  return (
    <section className="white-card" style={{ marginTop: 20, padding: "20px 24px" }}>
      <h2 style={{ display: "flex", alignItems: "center", gap: 8, margin: "0 0 10px", fontSize: 16 }}>
        {TEXT.title}
        {todos.length > 0 && (
          <span style={{ fontSize: 12, fontWeight: 800, color: "#fff", background: color.primary, padding: "0 9px", borderRadius: 999 }}>{todos.length}</span>
        )}
      </h2>
      {todos.length === 0 ? (
        <p style={{ color: color.muted, margin: 0 }}>{TEXT.none}</p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {todos.map((t, i) => (
            <li key={t.key} style={{ borderTop: i === 0 ? "none" : `1px solid ${color.border}` }}>
              <Link
                href={t.href}
                style={{
                  display: "flex",
                  gap: 12,
                  alignItems: "center",
                  padding: "12px 4px",
                  color: color.text,
                  textDecoration: "none",
                }}
              >
                <span
                  style={{ fontSize: 12, fontWeight: 700, color: TAG[t.group].fg, background: TAG[t.group].bg, padding: "2px 10px", borderRadius: 6, whiteSpace: "nowrap" }}
                >
                  {GROUPS[t.group].name}
                </span>
                <span aria-hidden style={{ color: color.warning }}>⚠</span>
                <span>{t.text}</span>
                <span aria-hidden style={{ marginLeft: "auto", color: color.info, fontWeight: 700 }}>›</span>
              </Link>
              {/* 서버가 아직 옛 응답(mails 없음)을 주는 순간에도 화면이 깨지지 않게 */}
              {(t.mails ?? []).length > 0 && (
                <ul style={{ display: "flex", flexWrap: "wrap", gap: 6, listStyle: "none", margin: "-4px 0 12px", padding: "0 0 0 4px" }}>
                  {(t.mails ?? []).map((m) => (
                    <li key={m.id}>
                      <Link
                        href={mailHref(t.href, m.id)}
                        style={{ display: "inline-block", fontSize: 13, color: color.info, background: color.primarySoft, padding: "3px 10px", borderRadius: 999, textDecoration: "none" }}
                      >
                        {mailName(m, names)}
                        {t.key === "draft_warnings" && ` · ${TEXT.warnings(m.warnings)}`}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
