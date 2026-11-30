-- Short Video Factory: schema. Workers connect with the service role / DATABASE_URL (bypasses RLS).
-- The admin web UI uses the logged-in user's session: RLS restricts everything to role='admin'.
create extension if not exists pgcrypto;

create table users (
  id uuid primary key references auth.users on delete cascade,
  email text, role text not null default 'viewer' check (role in ('admin','viewer')),
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create or replace function is_admin() returns boolean language sql stable security definer set search_path = public as
$$ select exists (select 1 from users where id = auth.uid() and role = 'admin') $$;

-- 最初にサインアップしたユーザーを管理者にする（以降は手動で付与）
create or replace function handle_new_user() returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into users (id, email, role) values (new.id, new.email, case when (select count(*) from users) = 0 then 'admin' else 'viewer' end);
  return new;
end $$;
create trigger on_auth_user_created after insert on auth.users for each row execute function handle_new_user();

create table genres (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique, name text not null,
  channel_name text default '', concept text default '', audience text default '',
  themes text[] not null default '{}', tone text default '',            -- 台本の文体
  voice jsonb not null default '{"speaker":3,"speed":1.05,"pitch":0,"intonation":1.1,"volume":1,"pause":0.35}',
  style jsonb not null default '{"bg":["#0b1020","#1d2b64"],"accent":"#ffcc33","text":"#ffffff","font":"Noto Sans CJK JP"}',
  subtitle jsonb not null default '{"preset":"pop","size":78,"highlight":"#ffcc33"}',
  bgm jsonb not null default '{"mood":"calm","volume":0.12}', sfx jsonb not null default '{}',
  template text not null default 'standard',
  banned_topics text[] not null default '{}', source_policy jsonb not null default '{"requires_sources":true,"priority":["gov","official","academic","news","other"]}',
  hashtag_policy jsonb not null default '{"youtube":["#shorts"],"tiktok":["#fyp"],"max":5}',
  monthly_target int not null default 15 check (monthly_target >= 0),
  post_times text[] not null default '{12:00,19:00}',
  enabled boolean not null default true, archived_at timestamptz,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);

create table channels (
  id uuid primary key default gen_random_uuid(),
  genre_id uuid references genres, platform text not null check (platform in ('youtube','tiktok')),
  display_name text not null, external_id text,
  status text not null default 'disconnected' check (status in ('connected','expiring','expired','disconnected','paused')),
  api_audited boolean not null default false,            -- TikTok Direct Post / YouTube audit status
  tiktok_mode text not null default 'inbox' check (tiktok_mode in ('inbox','direct')),
  auto_publish boolean not null default false,
  token_enc text, token_expires_at timestamptz,          -- AES-GCM encrypted JSON (refresh/access)
  archived_at timestamptz, created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);

create table video_projects (
  id uuid primary key default gen_random_uuid(),
  genre_id uuid not null references genres,
  month text not null,                                     -- YYYY-MM
  title text, topic jsonb not null default '{}', theme_key text,
  status text not null default 'planned' check (status in ('planned','scripting','assets','voice','render','qc','upload','ready','published','hold','failed','cancelled')),
  stage text, hold_reason text, hold_detail jsonb,
  duration_target int not null default 80 check (duration_target between 8 and 180),
  version int not null default 1, parent_id uuid references video_projects,
  idempotency_key text unique, drive_folder_id text, final_drive_file_id text, thumbnail_drive_file_id text,
  duration_sec numeric, contains_ai boolean not null default false,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create index on video_projects (genre_id, month);

create table video_scripts (
  id uuid primary key default gen_random_uuid(), project_id uuid not null references video_projects on delete cascade,
  version int not null default 1, title text, hook text, narration text,
  scenes jsonb not null default '[]', captions text, hashtags text[] default '{}',
  facts jsonb not null default '[]', sources jsonb not null default '[]', similarity jsonb not null default '{}',
  structure text, created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
  unique (project_id, version)
);
create table video_scenes (
  id uuid primary key default gen_random_uuid(), project_id uuid not null references video_projects on delete cascade,
  idx int not null, narration text, on_screen jsonb not null default '{}',
  visual_kind text, visual_prompt text, importance numeric default 0.5,
  asset_id uuid, drive_file_id text, start_sec numeric, duration_sec numeric,
  ai_generated boolean not null default false, status text not null default 'pending',
  created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
  unique (project_id, idx)
);

create table assets (
  id uuid primary key default gen_random_uuid(),
  name text not null, kind text not null check (kind in ('bgm','sfx','background','transition','font','overlay','illustration','motion','video','image','license_doc')),
  drive_file_id text, sha256 text unique, mime text, size_bytes bigint,
  source text, source_url text, creator text, tags text[] not null default '{}', genres text[] not null default '{}',
  mood text, duration_sec numeric, asset_version int not null default 1,
  archived_at timestamptz, created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table asset_licenses (
  id uuid primary key default gen_random_uuid(), asset_id uuid not null unique references assets on delete cascade,
  license_name text not null default 'unknown', terms_url text,
  commercial_ok boolean, youtube_ok boolean, tiktok_ok boolean,                      -- null = 未確認（使用不可）
  attribution_required boolean not null default false, credit_text text,
  evidence_drive_file_id text, expires_at timestamptz, checked_at timestamptz,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table asset_usages (
  id uuid primary key default gen_random_uuid(), asset_id uuid not null references assets,
  project_id uuid not null references video_projects on delete cascade, scene_idx int,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table generated_files (
  id uuid primary key default gen_random_uuid(), project_id uuid references video_projects on delete cascade,
  kind text not null, name text not null, drive_file_id text, sha256 text, size_bytes bigint,
  meta jsonb not null default '{}', version int not null default 1,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table drive_files (
  id uuid primary key default gen_random_uuid(), drive_file_id text not null unique, parent_id text,
  path text, name text, mime text, size_bytes bigint, sha256 text, project_id uuid,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);

create table video_jobs (
  id uuid primary key default gen_random_uuid(), project_id uuid references video_projects on delete cascade,
  kind text not null, status text not null default 'PENDING' check (status in ('PENDING','RUNNING','SUCCESS','FAILED','RETRYING','CANCELLED','HOLD')),
  attempts int not null default 0, max_attempts int not null default 3, run_after timestamptz not null default now(),
  locked_by text, locked_at timestamptz, idempotency_key text unique,
  payload jsonb not null default '{}', result jsonb, error text,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create index on video_jobs (status, run_after);

create table ai_budget (
  month text not null, category text not null check (category in ('base','regen','reserve')),
  limit_usd numeric not null, spent_usd numeric not null default 0, reserved_usd numeric not null default 0,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
  primary key (month, category), check (spent_usd >= 0 and reserved_usd >= 0)
);
create table ai_usage_logs (
  id uuid primary key default gen_random_uuid(), project_id uuid references video_projects on delete set null,
  provider text not null, model text not null, kind text not null,   -- generate|draft|regenerate|edit|text|grounding
  units numeric, unit_label text, unit_cost numeric, cost_usd numeric not null default 0, billed boolean not null default false,
  tokens_in int, tokens_out int, resolution text, category text, month text not null,
  interaction_id text, estimated_usd numeric, reconciled boolean not null default false,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create index on ai_usage_logs (month);

create table quality_reports (
  id uuid primary key default gen_random_uuid(), project_id uuid not null references video_projects on delete cascade,
  version int not null default 1, passed boolean not null, checks jsonb not null default '[]', summary text,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table metadata (
  id uuid primary key default gen_random_uuid(), project_id uuid not null references video_projects on delete cascade,
  platform text not null check (platform in ('master','youtube','tiktok')),
  title text, caption text, description text, hashtags text[] default '{}',
  schedule_at timestamptz, visibility text default 'private', thumbnail_drive_file_id text, credits text,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
  unique (project_id, platform)
);
create table publishing_jobs (
  id uuid primary key default gen_random_uuid(), project_id uuid not null references video_projects on delete cascade,
  channel_id uuid references channels, platform text not null check (platform in ('youtube','tiktok')),
  status text not null default 'queued' check (status in ('unposted','queued','publishing','published','failed','retry','needs_human',
    'api_transfer_wait','tiktok_transferring','tiktok_confirm_wait','tiktok_post_wait')),
  scheduled_at timestamptz, external_id text, external_url text, tiktok_publish_id text, upload_expires_at timestamptz,
  attempts int not null default 0, error text, idempotency_key text not null unique,
  published_at timestamptz, created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table publishing_logs (
  id uuid primary key default gen_random_uuid(), publishing_job_id uuid references publishing_jobs on delete cascade,
  event text not null, detail jsonb not null default '{}', created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table system_settings (
  key text primary key, value jsonb not null, created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table error_logs (
  id uuid primary key default gen_random_uuid(), project_id uuid, job_id uuid, source text, message text not null,
  detail jsonb not null default '{}', created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);

-- updated_at trigger
create or replace function touch_updated_at() returns trigger language plpgsql as $$ begin new.updated_at = now(); return new; end $$;
do $$ declare t text; begin
  for t in select table_name from information_schema.columns where table_schema='public' and column_name='updated_at' loop
    execute format('create trigger touch before update on %I for each row execute function touch_updated_at()', t);
  end loop;
end $$;

-- RLS: 管理者のみ（ワーカーはサービスロール/直接DB接続）。物理削除はUIから行わない運用（archived_at/status）。
do $$ declare t text; begin
  for t in select table_name from information_schema.tables where table_schema='public' and table_type='BASE TABLE' loop
    execute format('alter table %I enable row level security', t);
    if t = 'users' then
      execute 'create policy self_read on users for select using (id = auth.uid() or is_admin())';
      execute 'create policy admin_write on users for all using (is_admin()) with check (is_admin())';
    else
      execute format('create policy admin_all on %I for all using (is_admin()) with check (is_admin())', t);
    end if;
  end loop;
end $$;
-- OAuthトークン列はブラウザ(管理者セッション)にも渡さない。テーブル全体のSELECTを外し、token_enc以外の列だけ許可する
-- (列単位のREVOKEだけでは、テーブル単位のGRANTがある場合に無効なため)
revoke select on channels from authenticated, anon;
grant select (id, genre_id, platform, display_name, external_id, status, api_audited, tiktok_mode, auto_publish, token_expires_at, archived_at, created_at, updated_at) on channels to authenticated;
revoke all on system_settings from anon;

-- 初期データ: ジャンルA/B と 月次AI予算（$20）
insert into genres (slug, name, concept, themes) values
 ('genre-a','ジャンルA','（管理画面で設定）','{}'),
 ('genre-b','ジャンルB','（管理画面で設定）','{}');
insert into system_settings (key, value) values
 ('ai_budget', '{"total":20,"base":16.8,"regen":1.2,"reserve":2.0,"billing_adjustment_usd":0}'),
 ('video', '{"min_sec":70,"max_sec":90,"fps":30,"width":1080,"height":1920}'),
 ('ai_video', '{"model":"gemini-omni-1.2-flash","resolution":"720p","seconds_per_video":8,"max_clips_per_video":1,"min_sec":3,"max_sec":15,"draft_resolution":"360p","rate_per_sec":{"360p":0.0232,"720p":0.07,"1080p":0.1043},"input_usd_per_mtok":1.5,"output_usd_per_mtok":12.0,"tokens_per_sec":{"360p":1931,"720p":5792,"1080p":8688}}'),
 ('models', '{"text":"gemini-3.6-flash","grounded":"gemini-3.5-flash-lite","groq":"llama-3.3-70b-versatile"}'),
 ('quality', '{"min_lufs":-20,"max_lufs":-10,"max_black_sec":1.5,"max_silence_sec":2.5,"similarity_block":0.55,"asr_min_ratio":0.85}'),
 ('storage', '{"min_free_gb":2}'),
 ('automation', '{"paused":false,"auto_publish_youtube":true,"youtube_visibility":"private","publish_per_day":2}');
