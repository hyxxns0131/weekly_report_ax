-- PC끼리 작업 공유 (2026-12-12 HS 결정, 팀원 요청 1~3단계).
-- 각 PC의 로컬 DB(data/weekly.db) 줄과 공유 설정 파일(data/*.json)을 한 표에 적는다.
-- 고객사 이름은 가명 ID 표기([C001] 등)로 바꿔서 올린다. 실제 이름은 각 PC가 구글 드라이브 고객사 목록으로 되돌린다.
-- publishable 키(anon)로 읽기·넣기·고치기 가능, 지우기는 막는다(정책 없음). 지운 줄은 deleted = true로 남긴다.
-- updated_at은 서버 시각으로 자동으로 채운다(PC 시계가 달라도 순서가 맞게).

create table if not exists public.team_sync (
  tbl         text        not null,              -- 로컬 표 이름 또는 'file'
  gkey        text        not null,              -- PC가 달라도 같은 값 (주차 시작일·항목 id 등)
  data        jsonb       not null default '{}'::jsonb,
  deleted     boolean     not null default false,
  updated_by  text,                              -- PC 구분용 임의 id (이름·메일 아님)
  updated_at  timestamptz not null default now(),
  primary key (tbl, gkey)
);

create index if not exists team_sync_updated_at on public.team_sync (updated_at);

create or replace function public.team_sync_touch() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists team_sync_touch on public.team_sync;
create trigger team_sync_touch before insert or update on public.team_sync
  for each row execute function public.team_sync_touch();

alter table public.team_sync enable row level security;

grant select, insert, update on public.team_sync to anon, authenticated;

create policy team_sync_select on public.team_sync
  for select to anon, authenticated using (true);
create policy team_sync_insert on public.team_sync
  for insert to anon, authenticated with check (true);
create policy team_sync_update on public.team_sync
  for update to anon, authenticated using (true) with check (true);

comment on table public.team_sync is 'PC끼리 작업 공유(로컬 DB 줄·설정 파일). 고객사는 가명 ID 표기. publishable 키로 읽기·쓰기(지우기 불가). 마이그레이션 202612120000';
