/** 外国語チャンネル(worker/factory/lang.py と同じ一覧)。管理画面の表示は日本語のまま、外国語の動画には日本語の注釈を付ける。 */
export const LANGS: Record<string, string> = { ja: "日本語", en: "英語(アメリカ)", "en-gb": "英語(イギリス)", es: "スペイン語", fr: "フランス語", it: "イタリア語", pt: "ポルトガル語(ブラジル)", de: "ドイツ語", ko: "韓国語" };
export const SHORT: Record<string, string> = { en: "英語", "en-gb": "英語", es: "西語", fr: "仏語", it: "伊語", pt: "葡語", de: "独語", ko: "韓国語" };
export const TTS_VOICES: [string, string][] = [["Puck", "元気"], ["Kore", "しっかり"], ["Charon", "解説向き"], ["Zephyr", "明るい"], ["Fenrir", "興奮気味"], ["Leda", "若々しい"], ["Orus", "しっかり"], ["Aoede", "軽やか"],
  ["Callirrhoe", "気さく"], ["Autonoe", "明るい"], ["Enceladus", "息まじり"], ["Iapetus", "はっきり"], ["Umbriel", "気さく"], ["Algieba", "なめらか"], ["Despina", "なめらか"], ["Erinome", "はっきり"],
  ["Algenib", "しゃがれ声"], ["Rasalgethi", "解説向き"], ["Laomedeia", "元気"], ["Achernar", "やわらか"], ["Alnilam", "しっかり"], ["Schedar", "落ち着き"], ["Gacrux", "大人っぽい"],
  ["Pulcherrima", "前向き"], ["Achird", "親しみやすい"], ["Zubenelgenubi", "カジュアル"], ["Vindemiatrix", "やさしい"], ["Sadachbia", "生き生き"], ["Sadaltager", "物知り"], ["Sulafat", "あたたかい"]];
/** 声の性別の目安(Googleの声一覧より)。 */
export const TTS_FEMALE = new Set(["Zephyr", "Kore", "Leda", "Aoede", "Callirrhoe", "Autonoe", "Despina", "Erinome", "Laomedeia", "Achernar", "Gacrux", "Pulcherrima", "Vindemiatrix", "Sulafat"]);
export const langOf = (g: any): string => (g && typeof g.language === "string" && g.language) || "ja";
