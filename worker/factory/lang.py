"""多言語(外国語チャンネル)。ジャンル(=チャンネル)ごとに言語を決める。日本語はVOICEVOX、それ以外はGemini 3.8 Flash TTSで読み上げる。
台本・タイトル・画面の文字・字幕・説明欄・ハッシュタグ・サムネはその言語で作り、管理画面用に日本語訳(title_ja)を残す。"""
from __future__ import annotations

# code: 管理画面の表示名 / AIへ伝える言語名 / 既定の声 / 1秒あたりの文字数(読み上げの目安)
LANGS = {
    "ja": {"name": "日本語", "llm": "Japanese", "voice": None, "cps": 6.6},
    "en": {"name": "英語(アメリカ)", "llm": "English (American)", "voice": "Puck", "cps": 14.5},
    "en-gb": {"name": "英語(イギリス)", "llm": "English (British)", "voice": "Charon", "cps": 14.5},
    "es": {"name": "スペイン語", "llm": "Spanish", "voice": "Kore", "cps": 15.5},
    "fr": {"name": "フランス語", "llm": "French", "voice": "Aoede", "cps": 15.0},
    "it": {"name": "イタリア語", "llm": "Italian", "voice": "Leda", "cps": 15.0},
    "pt": {"name": "ポルトガル語(ブラジル)", "llm": "Brazilian Portuguese", "voice": "Fenrir", "cps": 15.0},
    "de": {"name": "ドイツ語", "llm": "German", "voice": "Orus", "cps": 14.0},
    "ko": {"name": "韓国語", "llm": "Korean", "voice": "Kore", "cps": 7.5},
}
# Gemini TTSの声(どの言語でも使える)。名前: 声の特徴
TTS_VOICES = {"Zephyr": "明るい", "Puck": "元気", "Charon": "解説向き", "Kore": "しっかり", "Fenrir": "興奮気味", "Leda": "若々しい", "Orus": "しっかり", "Aoede": "軽やか",
              "Callirrhoe": "気さく", "Autonoe": "明るい", "Enceladus": "息まじり", "Iapetus": "はっきり", "Umbriel": "気さく", "Algieba": "なめらか", "Despina": "なめらか",
              "Erinome": "はっきり", "Algenib": "しゃがれ声", "Rasalgethi": "解説向き", "Laomedeia": "元気", "Achernar": "やわらか", "Alnilam": "しっかり", "Schedar": "落ち着き",
              "Gacrux": "大人っぽい", "Pulcherrima": "前向き", "Achird": "親しみやすい", "Zubenelgenubi": "カジュアル", "Vindemiatrix": "やさしい", "Sadachbia": "生き生き",
              "Sadaltager": "物知り", "Sulafat": "あたたかい"}
EMOTION_STYLE = {"smile": "cheerful and friendly", "surprise": "surprised and excited", "confused": "puzzled", "serious": "serious and calm", "sad": "sad and soft",
                 "angry": "annoyed", "cry": "tearful", "depressed": "gloomy and low", "panic": "panicked and fast", "smug": "smug and confident", "mock": "teasing"}

# 説明欄・画面などの決まり文句
TEXT = {
    "ja": {"related": "【関連動画】", "series": "▶ シリーズまとめ", "ai": "※この動画の一部の映像・音声はAIで生成しています。", "sources": "【出典】", "credits": "【クレジット】",
           "chapters": "【チャプター】", "thanks1": "見てくれて", "thanks2": "ありがとう！", "like": "高評価", "sub": "チャンネル登録", "follow": "フォローしてね",
           "tt_promo": "▼TikTokでも毎日投稿中！ショートの新作はこちら", "yt_promo": "▶YouTube「{name}」で{what}公開中！プロフィールのリンクから見られます",
           "yt_long": "長編・総集編も", "yt_other": "他の動画も", "compilation": "総集編", "opening": "オープニング"},
    "en": {"related": "Related videos", "series": "▶ Full series", "ai": "*Some visuals/audio in this video were generated with AI.", "sources": "Sources", "credits": "Credits",
           "chapters": "Chapters", "thanks1": "Thanks for", "thanks2": "watching!", "like": "Like", "sub": "Subscribe", "follow": "Follow for more",
           "tt_promo": "▼Daily Shorts on TikTok too!", "yt_promo": "▶{what} on YouTube \"{name}\" — link in profile!",
           "yt_long": "Longer videos & compilations", "yt_other": "More videos", "compilation": "Compilation", "opening": "Intro"},
    "es": {"related": "Videos relacionados", "series": "▶ Serie completa", "ai": "*Parte de las imágenes/audio de este video se generó con IA.", "sources": "Fuentes", "credits": "Créditos",
           "chapters": "Capítulos", "thanks1": "¡Gracias por", "thanks2": "verlo!", "like": "Me gusta", "sub": "Suscríbete", "follow": "Síguenos",
           "tt_promo": "▼¡También publicamos a diario en TikTok!", "yt_promo": "▶{what} en YouTube \"{name}\" — ¡enlace en el perfil!",
           "yt_long": "Videos largos y recopilaciones", "yt_other": "Más videos", "compilation": "Recopilación", "opening": "Intro"},
    "fr": {"related": "Vidéos associées", "series": "▶ Toute la série", "ai": "*Certaines images/voix de cette vidéo ont été générées par IA.", "sources": "Sources", "credits": "Crédits",
           "chapters": "Chapitres", "thanks1": "Merci", "thanks2": "d'avoir regardé !", "like": "J'aime", "sub": "Abonne-toi", "follow": "Abonne-toi",
           "tt_promo": "▼Aussi tous les jours sur TikTok !", "yt_promo": "▶{what} sur YouTube « {name} » — lien dans le profil !",
           "yt_long": "Vidéos longues et compilations", "yt_other": "Plus de vidéos", "compilation": "Compilation", "opening": "Intro"},
    "it": {"related": "Video correlati", "series": "▶ Serie completa", "ai": "*Alcune immagini/audio di questo video sono generati con l'IA.", "sources": "Fonti", "credits": "Crediti",
           "chapters": "Capitoli", "thanks1": "Grazie per", "thanks2": "la visione!", "like": "Mi piace", "sub": "Iscriviti", "follow": "Seguici",
           "tt_promo": "▼Ogni giorno anche su TikTok!", "yt_promo": "▶{what} su YouTube \"{name}\" — link nel profilo!",
           "yt_long": "Video lunghi e compilation", "yt_other": "Altri video", "compilation": "Compilation", "opening": "Intro"},
    "pt": {"related": "Vídeos relacionados", "series": "▶ Série completa", "ai": "*Parte das imagens/áudio deste vídeo foi gerada por IA.", "sources": "Fontes", "credits": "Créditos",
           "chapters": "Capítulos", "thanks1": "Obrigado por", "thanks2": "assistir!", "like": "Curtir", "sub": "Inscreva-se", "follow": "Siga para mais",
           "tt_promo": "▼Também postamos todo dia no TikTok!", "yt_promo": "▶{what} no YouTube \"{name}\" — link no perfil!",
           "yt_long": "Vídeos longos e compilações", "yt_other": "Mais vídeos", "compilation": "Compilação", "opening": "Intro"},
}
TEXT["en-gb"] = TEXT["en"]


def of(genre: dict | None) -> str:
    """ジャンルの言語(未設定・不明は日本語)。"""
    v = ((genre or {}).get("language") or "ja").strip()
    return v if v in LANGS else "ja"

def is_ja(genre: dict | None) -> bool: return of(genre) == "ja"

def t(code: str, key: str, **kw) -> str:
    s = (TEXT.get(code) or TEXT["en"]).get(key) or TEXT["ja"][key]
    return s.format(**kw) if kw else s

def cps(code: str) -> float: return LANGS.get(code, LANGS["ja"])["cps"]

def llm_name(code: str) -> str: return LANGS.get(code, LANGS["ja"])["llm"]

def instruction(code: str) -> str:
    """台本・企画のAIへの言語指示(日本語以外の時だけ)。管理画面用に日本語訳も出させる。"""
    if code == "ja": return ""
    n = llm_name(code)
    return (f"\n【言語(最重要)】この動画は{n}圏の視聴者向け。title・hook・narration・lines・on_screen・caption・hashtags・description など視聴者に見える文字はすべて自然な{n}で書く(日本語を混ぜない・直訳調にしない・その国の視聴者に通じる例や単位を使う)。"
            f"JSONのキー名はそのまま。管理用に \"title_ja\"(タイトルの日本語訳) と \"summary_ja\"(内容の日本語の要約1〜2文) も入れる。")

def voice_for(genre: dict, v: dict | None = None, emotion: str | None = None) -> dict:
    """Gemini TTS用の声設定(声が未設定・不明なら言語の既定)。感情は読み方の指示(style)にする。"""
    code = of(genre); v = dict(v or {}); tv = v.get("tts_voice")
    if tv not in TTS_VOICES: tv = LANGS[code]["voice"] or "Kore"
    out = {**v, "tts_voice": tv, "lang": code}
    persona = (v.get("tts_style") or "").strip()[:200]                         # キャラごとの話し方(例: shy young girl, soft voice)
    st = "; ".join(x for x in (persona, EMOTION_STYLE.get(emotion or "")) if x)
    if st: out["style"] = st
    return out

SAMPLE = {"en": "Hey everyone! Today's story is a little bit creepy... are you ready?", "en-gb": "Hello there! Today's story is rather unsettling... shall we begin?",
          "es": "¡Hola a todos! La historia de hoy da un poco de miedo... ¿están listos?", "pt": "Olá, pessoal! A história de hoje é um pouco assustadora... vamos lá?",
          "fr": "Salut tout le monde ! L'histoire d'aujourd'hui fait un peu peur... vous êtes prêts ?", "de": "Hallo zusammen! Die heutige Geschichte ist ein bisschen gruselig... seid ihr bereit?",
          "ko": "안녕하세요 여러분! 오늘 이야기는 조금 무서워요... 준비됐나요?", "zh": "大家好！今天的故事有点吓人……准备好了吗？", "id": "Halo semuanya! Cerita hari ini agak seram... sudah siap?",
          "it": "Ciao a tutti! La storia di oggi fa un po' paura... siete pronti?"}

def sample_text(code: str) -> str:
    return SAMPLE.get(code) or SAMPLE.get(code.split("-")[0]) or SAMPLE["en"]
