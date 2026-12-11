-- 横長動画: 総集編(ショートのまとめ・通常動画のテーマ別まとめ)と、ショートにしない8分以上の通常動画
alter table video_projects add column if not exists format text not null default 'short';
do $$ begin
  if not exists (select 1 from pg_constraint where conname = 'video_projects_format_check') then
    alter table video_projects add constraint video_projects_format_check check (format in ('short','long','compilation'));
  end if;
end $$;
alter table video_projects add column if not exists source_ids uuid[] not null default '{}';      -- 総集編の元動画
alter table video_projects drop constraint if exists video_projects_duration_target_check;
alter table video_projects add constraint video_projects_duration_target_check check (duration_target between 8 and 3600);
-- ジャンルごとの横長動画の設定(ショートとは別): {enabled, long_per_month, compilations_per_month, long_compilation, min_sec, max_sec, style:{...}, ai_thumbnail}
alter table genres add column if not exists long_settings jsonb not null default '{}'::jsonb;
-- 概要欄に載せる「自分の別チャンネル」の紹介文(チャンネルごと)
alter table channels add column if not exists promo_text text;
