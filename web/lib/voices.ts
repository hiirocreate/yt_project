/** VOICEVOXの話者(モデル)一覧。GitHub Actionsで取得した最新一覧(system_settings.voicevox_speakers)が無いときの初期値。 */
export type Speaker = { name: string; styles: { name: string; id: number }[] };
export const DEFAULT_SPEAKERS: Speaker[] = [
  { name: "四国めたん", styles: [{ name: "ノーマル", id: 2 }, { name: "あまあま", id: 0 }, { name: "ツンツン", id: 6 }, { name: "セクシー", id: 4 }, { name: "ささやき", id: 36 }, { name: "ヒソヒソ", id: 37 }] },
  { name: "ずんだもん", styles: [{ name: "ノーマル", id: 3 }, { name: "あまあま", id: 1 }, { name: "ツンツン", id: 7 }, { name: "セクシー", id: 5 }, { name: "ささやき", id: 22 }, { name: "ヒソヒソ", id: 38 }] },
  { name: "春日部つむぎ", styles: [{ name: "ノーマル", id: 8 }] },
  { name: "雨晴はう", styles: [{ name: "ノーマル", id: 10 }] },
  { name: "波音リツ", styles: [{ name: "ノーマル", id: 9 }] },
  { name: "玄野武宏", styles: [{ name: "ノーマル", id: 11 }, { name: "喜び", id: 39 }, { name: "ツンギレ", id: 40 }, { name: "悲しみ", id: 41 }] },
  { name: "白上虎太郎", styles: [{ name: "ふつう", id: 12 }, { name: "わーい", id: 32 }, { name: "びくびく", id: 33 }, { name: "おこ", id: 34 }, { name: "びえーん", id: 35 }] },
  { name: "青山龍星", styles: [{ name: "ノーマル", id: 13 }] },
  { name: "冥鳴ひまり", styles: [{ name: "ノーマル", id: 14 }] },
  { name: "九州そら", styles: [{ name: "ノーマル", id: 16 }, { name: "あまあま", id: 15 }, { name: "ツンツン", id: 18 }, { name: "セクシー", id: 17 }, { name: "ささやき", id: 19 }] },
  { name: "もち子さん", styles: [{ name: "ノーマル", id: 20 }] },
  { name: "剣崎雌雄", styles: [{ name: "ノーマル", id: 21 }] },
  { name: "WhiteCUL", styles: [{ name: "ノーマル", id: 23 }, { name: "たのしい", id: 24 }, { name: "かなしい", id: 25 }, { name: "びえーん", id: 26 }] },
  { name: "後鬼", styles: [{ name: "人間ver.", id: 27 }, { name: "ぬいぐるみver.", id: 28 }] },
  { name: "No.7", styles: [{ name: "ノーマル", id: 29 }, { name: "アナウンス", id: 30 }, { name: "読み聞かせ", id: 31 }] },
  { name: "ちび式じい", styles: [{ name: "ノーマル", id: 42 }] },
  { name: "櫻歌ミコ", styles: [{ name: "ノーマル", id: 43 }, { name: "第二形態", id: 44 }, { name: "ロリ", id: 45 }] },
  { name: "小夜/SAYO", styles: [{ name: "ノーマル", id: 46 }] },
  { name: "ナースロボ＿タイプＴ", styles: [{ name: "ノーマル", id: 47 }, { name: "楽々", id: 48 }, { name: "恐怖", id: 49 }, { name: "内緒話", id: 50 }] },
];
export const findVoice = (list: Speaker[], id: number) => { for (const sp of list) { const st = sp.styles.find((s) => s.id === id); if (st) return { speaker: sp, style: st }; } return null; };
export const voiceCredit = (name: string) => `VOICEVOX:${name}`;
