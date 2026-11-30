# Groq API 設定手順書（テキスト生成の代替）
1. [Groq Console](https://console.groq.com/keys) でAPIキーを作成 → `GROQ_API_KEY`。
2. 既定モデル: `llama-3.3-70b-versatile`（設定 `models.groq`）。提供状況・無料枠・レート制限は変わるため、公式を確認してください。
3. 動作: Geminiが429/障害のとき自動でGroqへ切替（`LLMRouter`）。Groqにはグラウンディングが無いため、根拠検索はGemini有料キーまたはWikipediaで行います。
4. 無料枠は保証されません。上限に達するとジョブは再試行（指数バックオフ）されます。
