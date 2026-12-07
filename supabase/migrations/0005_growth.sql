-- 伸ばす機能: コメント自動返信・再生データ・タイトルA/B・再生リスト
alter table channels add column if not exists playlists jsonb not null default '{}'::jsonb;      -- genre_id → YouTube再生リストID
alter table channels add column if not exists growth_note text;                                   -- 権限不足などの案内

create table if not exists yt_comments (
  id text primary key,                                     -- YouTubeのコメント(スレッド)ID
  channel_id uuid not null references channels on delete cascade,
  project_id uuid references video_projects on delete set null,
  video_id text not null, author text, text text, published_at timestamptz,
  status text not null default 'new' check (status in ('new','replied','skipped','failed')),
  reply_text text, reply_id text, skip_reason text, handled_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists yt_comments_status on yt_comments (status, created_at);

create table if not exists video_stats (
  video_id text not null, day date not null,
  project_id uuid references video_projects on delete set null, channel_id uuid references channels on delete cascade,
  views int not null default 0, likes int not null default 0, comments int not null default 0,
  avg_view_pct real, avg_view_sec real, subs_gained int not null default 0,
  primary key (video_id, day)
);

create table if not exists title_tests (
  id uuid primary key default gen_random_uuid(),
  video_id text not null, project_id uuid references video_projects on delete set null, channel_id uuid references channels on delete cascade,
  old_title text not null, new_title text not null, old_description text, new_description text, thumb_changed boolean not null default false,
  views_at_start int not null default 0, rate_before real, rate_after real,
  status text not null default 'running' check (status in ('running','kept','reverted','failed')),
  started_at timestamptz not null default now(), decided_at timestamptz
);
create unique index if not exists title_tests_one_per_video on title_tests (video_id);

do $$ declare t text; begin
  foreach t in array array['yt_comments','video_stats','title_tests'] loop
    execute format('alter table %I enable row level security', t);
    if not exists (select 1 from pg_policies where tablename = t and policyname = 'admin_all') then
      execute format('create policy admin_all on %I for all using (is_admin()) with check (is_admin())', t);
    end if;
  end loop;
end $$;
