-- YouTubeとTikTokの相互紹介: チャンネルのプロフィールURLとユーザー名(@から)
alter table channels add column if not exists profile_url text;
alter table channels add column if not exists handle text;
grant select (profile_url, handle) on channels to authenticated;
notify pgrst, 'reload schema';
