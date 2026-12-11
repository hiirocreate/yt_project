-- channels は認証情報(token_enc)を隠すため列ごとに閲覧を許可している。後から追加した列も管理画面で読めるようにする
grant select (growth_note, playlists, promo_text) on channels to authenticated;
notify pgrst, 'reload schema';
