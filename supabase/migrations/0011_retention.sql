-- 視聴維持(動画のどの部分で見続けられた/離脱したか)。YouTube Analyticsの視聴維持率グラフを、台本のシーンごとに対応させて保存する
create table if not exists video_retention (
  video_id text primary key,
  project_id uuid references video_projects on delete cascade,
  curve jsonb not null default '[]',      -- [[経過割合0-1, 視聴維持率]]
  scenes jsonb not null default '[]',     -- [{idx, start, end, keep_start, keep_end, drop_per_sec, rel, text, kind}]
  hook_keep real,                         -- 冒頭3秒の時点で残っている割合
  analysed_at timestamptz not null default now()
);
do $$ begin
  execute 'alter table video_retention enable row level security';
  if not exists (select 1 from pg_policies where tablename = 'video_retention' and policyname = 'admin_all') then
    execute 'create policy admin_all on video_retention for all using (is_admin()) with check (is_admin())';
  end if;
end $$;
notify pgrst, 'reload schema';
