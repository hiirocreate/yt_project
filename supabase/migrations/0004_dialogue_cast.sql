-- 掛け合い(2キャラ以上)用: 動画ごとの出演キャラクターと版を固定して保存
alter table video_projects add column if not exists cast_members jsonb not null default '[]'::jsonb;
