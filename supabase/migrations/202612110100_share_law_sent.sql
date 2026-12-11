-- law_sent를 팀원과 공유 (2026-12-11 HS 결정: 읽기+쓰기).
-- publishable 키(anon)로 읽기·넣기·고치기 가능. 지우기는 막는다(정책 없음).
-- 들어가는 값: 가명 고객사 ID · 법령명 · 시행일 · 주차 · new/reannounce. 고객사 이름·메일 본문은 없다.

grant select, insert, update on public.law_sent to anon, authenticated;

create policy law_sent_select on public.law_sent
  for select to anon, authenticated using (true);
create policy law_sent_insert on public.law_sent
  for insert to anon, authenticated with check (true);
create policy law_sent_update on public.law_sent
  for update to anon, authenticated using (true) with check (true);

comment on table public.law_sent is '고객사(가명 ID)별 받은 법령 안내 기록. 팀원 publishable 키로 읽기·쓰기(지우기 불가). 마이그레이션 202612110000·202612110100';
