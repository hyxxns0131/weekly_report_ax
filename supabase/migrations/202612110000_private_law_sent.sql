-- 비공개: 어느 고객사가 어느 법령 안내를 받았는지 (법령 재안내 받는 고객사 기록). PM 결정(2026-12-11 HS).
-- 보고서 자동 생성 [Gmail 임시보관함에 넣기]가 고객사 메일을 넣을 때 PM PC(secret 키)에서 적는다.
-- RLS 켜고 정책 없음 → publishable 키(anon)로는 읽기·쓰기 불가. secret 키(PM)로만 사용.
-- 고객사는 가명 ID(C001 등)만 둔다. 고객사 이름·메일 본문은 넣지 않는다 (AGENTS.md 0-3, 5-1).

create table if not exists public.law_sent (
  week_label    text not null,             -- 예: 2026년 12월 2주차
  law_key       text not null,             -- 법령명에서 공백을 뺀 값 (주마다 법령 id가 달라도 같게)
  customer_id   text not null,             -- 가명 ID
  run_id        integer,
  law_id        text,
  law_name      text not null,
  effective_at  date,
  kind          text not null,             -- new(이번 주 새 법령) · reannounce(재안내)
  saved_at      timestamptz not null default now(),
  primary key (week_label, law_key, customer_id)
);

create index if not exists law_sent_law_key_idx on public.law_sent (law_key);

alter table public.law_sent enable row level security;
revoke all on public.law_sent from anon, authenticated;
