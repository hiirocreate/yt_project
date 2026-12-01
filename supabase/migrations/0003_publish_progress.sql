-- 投稿の進み具合(%)。管理画面の投稿バーに使用。
alter table publishing_jobs add column if not exists progress smallint not null default 0 check (progress between 0 and 100);
-- 片方の媒体だけに投稿する「限定動画」の割合（既定30%）
update system_settings set value = value || '{"exclusive_ratio": 0.3}'::jsonb where key = 'automation' and not (value ? 'exclusive_ratio');
