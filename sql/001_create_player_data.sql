-- 사용자 하나당 한 줄로 진행 데이터를 JSON 통째로 담는다.
-- 클라이언트는 Supabase에 직접 접근하지 않고 hexpanse-server(비밀 키)를 거친다.
-- 그래서 RLS를 켜고 정책을 두지 않아 anon·authenticated 키로는 읽고 쓸 수 없게 한다.

create table if not exists public.player_data (
    user_id    uuid primary key references auth.users (id) on delete cascade,
    data       jsonb not null default '{}'::jsonb,
    updated_at timestamptz not null default now()
);

alter table public.player_data enable row level security;
