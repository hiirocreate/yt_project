-- AIキャラクター(2Dパペット)機能。既存テーブルは変更せず、追加のみ（既存機能に影響しない）。
-- モデル更新は character_versions に新しい行を追加（過去版は不変）。動画は使用した版を固定して保存＝過去動画を再現可能。
create table characters (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,                                   -- Character_001
  name text not null, description text default '',
  genre_ids uuid[] not null default '{}', media text[] not null default '{youtube,tiktok}',
  voice jsonb not null default '{"speaker":3,"speed":1.05,"pitch":0,"intonation":1.1,"volume":1,"pause":0.35,"credit":""}',
  personality text default '',                                  -- キャラ設定（口調など。台本生成に使用）
  layout_default text not null default 'left' check (layout_default in ('left','right','bottom','center','small')),
  current_version_id uuid,                                      -- 承認済みの最新版（動画制作が読み込む）
  status text not null default 'draft' check (status in ('draft','modeling','review','approved','archived')),
  drive_folder_id text, archived_at timestamptz,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table character_versions (
  id uuid primary key default gen_random_uuid(), character_id uuid not null references characters on delete cascade,
  version int not null, status text not null default 'building' check (status in ('building','review','approved','rejected','failed')),
  model jsonb not null default '{}',                            -- 2Dパペットのモデルデータ(表示系と分離)
  model_kind text not null default 'puppet2d' check (model_kind in ('puppet2d','static','live2d','spine')),
  fallback_level text not null default 'full' check (fallback_level in ('full','static')),  -- fullは口パク/瞬き可、staticは静止画のみ
  build_opts jsonb not null default '{}',                       -- 例: {"face_box":[x0,y0,x1,y1]} 自動推定の顔位置を手動指定
  report jsonb not null default '{}', preview_drive_file_id text, note text,
  approved_at timestamptz, created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
  unique (character_id, version)
);
create table character_assets (
  id uuid primary key default gen_random_uuid(), character_id uuid not null references characters on delete cascade,
  version_id uuid references character_versions,                -- null=版に依存しない原本(Original)
  kind text not null check (kind in ('original','variant','part','expression','mouth','pose','preview','model','license','matte')),
  name text not null, label text,                               -- label: mouth_open / eyes_closed / expr_smile / pose_point …
  drive_file_id text, sha256 text, width int, height int,
  source text not null default 'user' check (source in ('user','chatgpt','auto','synth','inpainted','manual')),  -- 補完/合成部分は元画像と区別
  meta jsonb not null default '{}', created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create index on character_assets (character_id, kind);
create table character_rights (
  id uuid primary key default gen_random_uuid(), character_id uuid not null references characters on delete cascade,
  kind text not null check (kind in ('illustration','voice','bgm','sfx','font','software','other')),
  holder text, license text, terms_url text, commercial_ok boolean, credit_text text, evidence_drive_file_id text,
  originality_checked boolean not null default false,           -- 既存キャラ/著名人に酷似していないことの確認
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
alter table video_projects add column character_id uuid references characters, add column character_version_id uuid references character_versions, add column character_fallback text;
alter table video_scenes add column emotion text, add column gesture text, add column char_layout text, add column char_visible boolean not null default true;

do $$ declare t text; begin
  foreach t in array array['characters','character_versions','character_assets','character_rights'] loop
    execute format('create trigger touch before update on %I for each row execute function touch_updated_at()', t);
    execute format('alter table %I enable row level security', t);
    execute format('create policy admin_all on %I for all using (is_admin()) with check (is_admin())', t);
  end loop;
end $$;
-- 確定済み版のモデルは不変（変更は新しい版として追加する）
create or replace function protect_approved_version() returns trigger language plpgsql as $$
begin
  if old.status = 'approved' and (new.model is distinct from old.model or new.version is distinct from old.version or new.character_id is distinct from old.character_id)
  then raise exception 'approved character version is immutable; create a new version'; end if;
  return new;
end $$;
create trigger protect_approved before update on character_versions for each row execute function protect_approved_version();
