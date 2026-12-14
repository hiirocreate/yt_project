-- 別ジャンルのチャンネルに投稿する(企画・台本・分析はジャンルごとに分けたまま)＋ジャンルごとの再生リストのオン・オフ
alter table genres add column if not exists publish_genre_id uuid references genres on delete set null;   -- null=このジャンルに連携したチャンネル
alter table genres add column if not exists playlist boolean not null default true;                     -- 投稿時にジャンル名の再生リストへ追加
notify pgrst, 'reload schema';
