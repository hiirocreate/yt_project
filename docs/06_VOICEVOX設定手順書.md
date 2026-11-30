# VOICEVOX 設定手順書
- 実行: GitHub Actionsの **serviceコンテナ** `voicevox/voicevox_engine:cpu-latest`（`voice-generation.yml`）。ローカルPC不要。
- 手元で試す場合: `docker run --rm -p 50021:50021 voicevox/voicevox_engine:cpu-latest` → `VOICEVOX_URL=http://127.0.0.1:50021`。
- 話者ID: エンジンの `GET /speakers` で確認（例: 3=ずんだもん ノーマル）。ジャンル設定（またはキャラクター設定）の「話者ID」に入力。

## 利用条件・クレジット（必ず確認）
- VOICEVOXソフトウェアの規約に加え、**使う音声ライブラリ（キャラクター）ごとの利用規約**があります（商用可否・クレジット表記・禁止用途）。公式: https://voicevox.hiroshiba.jp/ と各キャラクターの規約ページ。
- クレジットは「VOICEVOX:話者名」の形式が一般的です。ジャンル設定/キャラクター設定の「クレジット」に入力すると、**YouTubeの説明欄へ自動挿入**されます（TikTokは文字数制限のため管理画面に保持。必要に応じて動画内表記を追加してください）。
- 規約が確認できない話者は使わないでください。

## 読み間違い防止
数字・単位は読みに変換（例: 3776m → 三千七百七十六メートル）。固有名詞は `system_settings.reading_dict`（JSON: `{"表記":"読み"}`）またはジャンルの `voice.dictionary` に登録。生成音声はWhisper(small, CPU)で再認識し、台本との一致率が基準未満、または重要語が欠けたら**保留**します。

## 口パク
`audio_query` のモーラ（母音・子音の長さ）から口形を作成。取得できない場合は音量ベースの簡易口パクへ自動切替。
