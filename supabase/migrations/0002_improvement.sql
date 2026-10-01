create table improvement_proposals (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  genre_id uuid references genres,
  axis text not null, current_value text, suggested_value text, evidence text,
  status text not null default 'proposed' check (status in ('proposed','adopted','rejected')),
  created_at timestamptz not null default now()
);
alter table improvement_proposals enable row level security;
create policy "owner" on improvement_proposals for all using (user_id = auth.uid()) with check (user_id = auth.uid());
