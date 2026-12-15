-- 外国語チャンネル: ジャンル(チャンネル)ごとの言語。ja=日本語(VOICEVOX)、それ以外はGemini TTSで読み上げ、台本・説明欄もその言語で作る
alter table genres add column if not exists language text not null default 'ja';
notify pgrst, 'reload schema';
