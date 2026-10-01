-- Phase 1 schema. All tables RLS-protected by owner (user_id).
create extension if not exists pgcrypto;

create type license_status as enum ('commercial_ok','commercial_ng','needs_review');
create type job_status as enum ('PENDING','RUNNING','SUCCESS','FAILED','RETRYING','CANCELLED');
create type job_kind as enum ('research_job','script_job','factcheck_job','voice_job','asset_job','render_job','upload_job','analytics_job');
create type check_status as enum ('PASS','WARNING','BLOCKED');
create type post_mode as enum ('auto','review','none');
create type platform as enum ('youtube','tiktok','instagram');
create type fact_class as enum ('FACT','UNCONFIRMED','RUMOR','FICTION');

create table genres (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  slug text not null, name text not null, description text default '',
  enabled boolean not null default true,
  videos_per_day int not null default 2 check (videos_per_day between 0 and 20),
  post_times text[] not null default '{12:00,18:00}',
  voice_id uuid, bgm_id uuid,
  subtitle_style text not null default 'plain',
  script_prompt text default '',
  deleted_at timestamptz, created_at timestamptz not null default now(),
  unique (user_id, slug)
);

create table social_accounts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  genre_id uuid references genres,
  platform platform not null, display_name text not null,
  post_mode post_mode not null default 'review',
  post_times text[] default '{}',
  status text not null default 'disconnected' check (status in ('connected','expiring','expired','disconnected','paused')),
  api_audit_status text default 'unaudited',
  access_token_enc text, refresh_token_enc text, token_expires_at timestamptz, -- encrypted at app layer
  deleted_at timestamptz, created_at timestamptz not null default now()
);

create table content_sources (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  genre_id uuid not null references genres,
  name text not null, source_type text not null, url text,
  author text, license text, license_url text,
  enabled boolean not null default true, crawl_interval_min int not null default 360,
  created_at timestamptz not null default now()
);

create table research_items (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  genre_id uuid not null references genres,
  title text not null, summary text, theme_hash text,
  genre_meta jsonb not null default '{}', -- SCP no./Level/origin/thread url etc.
  scores jsonb not null default '{}',
  status text not null default 'candidate' check (status in ('candidate','used','duplicate','rejected')),
  created_at timestamptz not null default now()
);
create table research_sources (
  id uuid primary key default gen_random_uuid(),
  research_item_id uuid not null references research_items on delete cascade,
  source_id uuid references content_sources,
  source_url text not null, source_name text, source_author text,
  license text, license_url text, fetched_at timestamptz default now()
);

create table prompt_versions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  agent_name text not null, genre_id uuid references genres,
  version int not null, prompt text not null, active boolean not null default false,
  created_at timestamptz not null default now(),
  unique (user_id, agent_name, genre_id, version)
);

create table videos (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  genre_id uuid not null references genres,
  research_item_id uuid references research_items,
  parent_video_id uuid references videos, version int not null default 1,
  title text, description text, duration_sec int check (duration_sec between 70 and 180),
  status text not null default 'draft',
  storage_path text, width int default 1080, height int default 1920,
  contains_ai_generated_content boolean not null default false,
  script_structure_id text, visual_structure_id text, voice_id uuid, music_id uuid, effect_profile_id text,
  generation_log jsonb not null default '{}', -- models/providers/prompts for full reproducibility
  created_at timestamptz not null default now()
);

create table scripts (
  id uuid primary key default gen_random_uuid(),
  video_id uuid not null references videos on delete cascade,
  version int not null default 1, body text not null,
  originality_score numeric, fact_report jsonb default '[]',
  created_at timestamptz not null default now()
);
create table script_versions (
  id uuid primary key default gen_random_uuid(),
  script_id uuid not null references scripts on delete cascade,
  version int not null, body text not null, note text, created_at timestamptz not null default now()
);

create table scenes (
  id uuid primary key default gen_random_uuid(),
  video_id uuid not null references videos on delete cascade,
  idx int not null, narration text, duration_sec numeric, asset_id uuid,
  is_ai_generated boolean not null default false,
  ai_provider text, ai_model text, prompt text, generated_at timestamptz,
  fact_class fact_class default 'UNCONFIRMED',
  unique (video_id, idx)
);

create table assets (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  kind text not null check (kind in ('image','video','bgm','sfx','voice')),
  category text, file_path text not null, mime text, size_bytes bigint,
  ai_generated boolean not null default false,
  gen_meta jsonb default '{}', -- prompt/model/provider/generated_at
  created_at timestamptz not null default now()
);
create table asset_licenses (
  asset_id uuid primary key references assets on delete cascade,
  source text, source_url text, creator text, license text, license_url text,
  commercial_use license_status not null default 'needs_review',
  attribution_required boolean not null default false
);

create table voices (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  name text not null, provider text not null, model text, voice text,
  license text, license_url text,
  commercial_use license_status not null default 'needs_review',
  user_owned_rights_confirmed boolean not null default false, -- required for UserVoice
  created_at timestamptz not null default now()
);
create table music (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  file text not null, genre text, license text, license_url text,
  commercial_use license_status not null default 'needs_review'
);
create table sound_effects (like music including all);

create table video_jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  video_id uuid references videos on delete cascade,
  kind job_kind not null, status job_status not null default 'PENDING',
  attempts int not null default 0, max_attempts int not null default 3,
  run_after timestamptz not null default now(),
  error_what text, error_cause text, error_action text, -- human-readable
  payload jsonb default '{}', created_at timestamptz not null default now(), updated_at timestamptz default now()
);

create table posts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  video_id uuid not null references videos,
  account_id uuid not null references social_accounts,
  platform platform not null,
  title text, description text, hashtags text[],
  status text not null default 'waiting' check (status in ('waiting','scheduled','publishing','published','failed','cancelled')),
  scheduled_at timestamptz,
  idempotency_key text not null,
  publish_id text, post_id text, post_url text, published_at timestamptz,
  visibility text, is_aigc boolean default false,
  error_what text, error_cause text, error_action text, attempts int default 0,
  created_at timestamptz not null default now(),
  unique (idempotency_key),
  unique (platform, account_id, video_id)
);

create table post_metrics (
  id uuid primary key default gen_random_uuid(),
  post_id uuid not null references posts on delete cascade,
  window text not null check (window in ('1h','6h','24h','48h','7d')),
  views bigint default 0, likes bigint default 0, comments bigint default 0,
  shares bigint default 0, saves bigint default 0, followers_gained bigint default 0,
  fetched_at timestamptz not null default now(),
  unique (post_id, window)
);

create table provider_settings (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users on delete cascade,
  kind text not null, name text not null, enabled boolean not null default true,
  is_paid boolean not null default false, monthly_limit numeric, monthly_usage numeric default 0,
  config_enc text, -- API keys encrypted, server only
  unique (user_id, kind, name)
);

create table compliance_checks (
  id uuid primary key default gen_random_uuid(),
  video_id uuid not null references videos on delete cascade,
  originality_status check_status, license_status check_status, source_status check_status,
  ai_status check_status, platform_status check_status, overall_status check_status not null,
  warnings jsonb default '[]', created_at timestamptz not null default now()
);

create table system_logs (
  id bigint generated always as identity primary key,
  user_id uuid, job_id uuid, provider text, operation text not null,
  status text, detail jsonb default '{}', -- never store secrets
  created_at timestamptz not null default now()
);

create table user_settings (
  user_id uuid primary key references auth.users on delete cascade,
  retention_days int default 30, full_auto boolean default false,
  default_duration text default 'auto', onboarded boolean default false
);

-- RLS: owner-only on every table with user_id
do $$ declare t text; begin
  for t in select unnest(array['genres','social_accounts','content_sources','research_items','prompt_versions','videos','assets','voices','music','sound_effects','video_jobs','posts','provider_settings','user_settings','system_logs']) loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy "owner" on %I for all using (user_id = auth.uid()) with check (user_id = auth.uid())', t);
  end loop;
end $$;
-- child tables: via parent ownership
alter table research_sources enable row level security;
create policy "owner" on research_sources for all using (exists (select 1 from research_items r where r.id=research_item_id and r.user_id=auth.uid()));
alter table scripts enable row level security;
create policy "owner" on scripts for all using (exists (select 1 from videos v where v.id=video_id and v.user_id=auth.uid()));
alter table script_versions enable row level security;
create policy "owner" on script_versions for all using (exists (select 1 from scripts s join videos v on v.id=s.video_id where s.id=script_id and v.user_id=auth.uid()));
alter table scenes enable row level security;
create policy "owner" on scenes for all using (exists (select 1 from videos v where v.id=video_id and v.user_id=auth.uid()));
alter table asset_licenses enable row level security;
create policy "owner" on asset_licenses for all using (exists (select 1 from assets a where a.id=asset_id and a.user_id=auth.uid()));
alter table post_metrics enable row level security;
create policy "owner" on post_metrics for all using (exists (select 1 from posts p where p.id=post_id and p.user_id=auth.uid()));
alter table compliance_checks enable row level security;
create policy "owner" on compliance_checks for all using (exists (select 1 from videos v where v.id=video_id and v.user_id=auth.uid()));
