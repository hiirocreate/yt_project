"""台本生成（タイトル/フック/ナレーション/シーン/字幕/映像プロンプト/BGM/出典/ファクト）。構成はテーマに応じて選び、直近と同一構成を避ける。"""
from __future__ import annotations
import json, random, re
from .db import Repo
from .similarity import max_similarity
from .errors import HoldForReview

STRUCTURES = {
    "question": "冒頭で意外な問いを投げ、答えを引っ張って本題→結論→余韻",
    "shock":    "驚きの事実(数値)から入り、背景→仕組み→意味→まとめ",
    "story":    "小さなエピソードから入り、課題→転換→解決→教訓",
    "myth":     "よくある誤解を提示し、実は…と覆して根拠→正しい理解→一言",
    "list":     "「ポイントは3つ」と宣言→各ポイントを短く→最後に全体像",
    "compare":  "AとBの対比で始め、違いの理由→具体例→どちらを選ぶか",
}
CHARS_PER_SEC = 6.6   # VOICEVOX 話速1.05のナレーション目安
TEMPO = ("1シーン=1つの情報。1文は35字以内、短い文と少し長い文を混ぜてリズムを作る。"
         "最初の1文は20字以内で、結論の手前まで言い切る強い一言(問い・意外な事実・否定)。挨拶・自己紹介・「今回は〜を解説します」は書かない。"
         "前置き・つなぎの言葉(さて/それでは/ということで/皆さん/見ていきましょう/いかがでしたか/について解説)は使わない。同じ内容を言い直さない。"
         "中盤(4割あたり)に「でも実は」「ここからが本題」のような引き直しを1回入れ、答えは引っ張りすぎず次のシーンで出す。最後の1文は短く言い切る。")
TEMPO_THREAD = ("1レスは基本15〜40字、長くても60字。長い説明は2レスに分けるか住人のツッコミを挟む。"
                "テンポ良く「振り→反応→ボケ/ツッコミ→オチ」を繰り返す。短い相づち・反応レス(それな/草/ファッ!?/マジか 等、12字以内)は続けてもよく、その場合は kind を aizuchi にする(読み上げの間を詰めてテンポよく流す)。"
                "各ビューの落ちのレス・最後の落ちのレスは短く(25字以内)切れ味よく。スレ冒頭のイッチの1レス目で話題と興味を一気に提示する。")
SPEECH = {"desu": "口調は「です・ます」の丁寧語。ただし語尾を変化させる(「です」「ます」を3文続けない。体言止め・問いかけ・「〜なんです」を混ぜる)。",
          "casual": "口調は友達に話すようなくだけた話し言葉(「〜だよ」「〜なんだ」「〜じゃん」「〜だった」、体言止め・問いかけ)。「です・ます」は使わない。"}

def speech_of(genre: dict) -> str:
    v = (genre.get("style") or {}).get("speech"); return v if v in SPEECH else "desu"

FILLERS = ("いかがでしたか", "見ていきましょう", "について解説", "ということで", "それでは", "さて、", "皆さん", "みなさん", "ご存知でしょうか")

def choose_structure(db: Repo, genre_id: str, rnd: random.Random | None = None) -> str:
    rnd = rnd or random.Random(); last = db.q("select structure from video_scripts s join video_projects p on p.id=s.project_id where p.genre_id=%s order by s.created_at desc limit 2", [genre_id])
    recent = [r["structure"] for r in last]; pool = [k for k in STRUCTURES if k not in recent] or list(STRUCTURES)
    try:                                                        # 再生データで伸びた構成ほど選ばれやすく(伸びない構成も少しは試す)
        sc = ((db.setting("growth_insights") or {}).get(str(genre_id)) or {}).get("structure_score") or {}
        if sc and db.setting("growth").get("use_insights", True):
            return rnd.choices(pool, weights=[min(max(float(sc.get(k, 1.0)), 0.3), 3.0) for k in pool])[0]
    except Exception: pass
    return rnd.choice(pool)

def trend_note(topic: dict) -> str:
    """伸びている類似動画の需要に乗った企画の時: 何が刺さっているかを台本にも伝える(丸写しは禁止)。"""
    tr = (topic or {}).get("trend")
    if not tr: return ""
    return (f"\n【伸びている需要】類似ジャンルで今伸びている動画「{tr.get('title')}」({tr.get('per_day', 0):,}回/日)と同じ需要に応える回。"
            f"刺さっている理由: {tr.get('why') or '—'}。その理由(つかみの強さ・感情の動き・オチの型)を自分の内容で再現する。言い回し・構成・固有名の流用は禁止。")

def news_note(topic: dict) -> str:
    """時事ネタの指示(企画でニュースが選ばれた時だけ)。"""
    nw = (topic or {}).get("news")
    if not nw: return trend_note(topic)
    base = f"ニュース「{nw.get('headline')}」({nw.get('date')}・要点: {nw.get('summary')})"
    if nw.get("mode") == "theme": return trend_note(topic) + f"\n【時事ネタ】この動画は{base}を題材にする。いつの話か分かるように「先日」「{nw.get('date')}に」などと示し、報道されている範囲を超えて断定しない。個人を揶揄しない。"
    return trend_note(topic) + f"\n【時事ネタ(一言だけ)】最近の{base}に、冒頭か締めで自然に一言だけ触れる(本題の邪魔をしない・こじつけない・報道の範囲を超えて断定しない)。"

def build_prompt(topic: dict, genre: dict, structure: str, target_sec: int, material: str, sources: list[dict], revise: str = "", character: dict | None = None, cast: list[dict] | None = None, relation: dict | None = None) -> str:
    from . import lang as L
    code = L.of(genre); n = int(target_sec * (CHARS_PER_SEC if code == "ja" else L.cps(code))); k = min(max(round(target_sec * CHARS_PER_SEC / 34), 6), 12)
    src = "\n".join(f"- [{s['rank']}] {s['title']} {s['url']}" for s in sources) or "（情報源なし）"
    char = ""
    if character:
        char = (f"\n【キャラクター】解説役は「{character['name']}」。口調・性格: {character.get('personality') or '親しみやすく元気'}。台本はこのキャラクターのセリフとして自然な話し言葉にする。"
                "各sceneに emotion(neutral|smile|surprise|confused|serious|sad|angry|cry|depressed|panic|smug|mock)、gesture(idle|explain|point|think|surprise|joy|trouble)、必要なら char_layout(left|right|bottom|center|small)、"
                "図解に集中させたい場面は char_visible:false を付ける。表情やジェスチャーは場面の内容に合う時だけ付け、頻繁に変えない（同じ表情が続いてよい）。")
    if cast and len(cast) >= 2:
        who = " / ".join(f"{m['role']}=「{m['name']}」(口調・性格: {m.get('personality') or '自然な話し言葉'})" for m in cast)
        char = (f"\n【掛け合い】{who} の2人の会話で進める。役割: Aは解説役、Bは聞き役(驚く・質問する・ツッコむ)。"
                "各sceneに lines:[{\"speaker\":\"A|B\",\"text\":\"1文(25字以内)\",\"emotion\":\"neutral|smile|surprise|confused|serious|sad|angry|cry|depressed|panic|smug|mock\"}] を2〜4個。"
                "Bのセリフは全体の3〜4割。説明の丸投げではなく、自然なリアクションと短いやり取りにする。narrationは各linesのtextを順につなげたものにする。")
        r = relation or {}
        if r.get("cast_relation"): char += f"2人の関係性・雰囲気: {r['cast_relation']}。この関係が会話の口調・呼び方・ボケとツッコミに自然に表れるようにする。"
        if r.get("cast_call_ab"): char += f"AはBを「{r['cast_call_ab']}」と呼ぶ。"
        if r.get("cast_call_ba"): char += f"BはAを「{r['cast_call_ba']}」と呼ぶ。"
    return f"""ショート動画の台本を日本語で作ってください。{char}目標尺{target_sec}秒、ナレーション合計およそ{n}文字(±12%)。
ジャンル: {genre['name']} / 文体: {genre.get('tone') or '親しみやすく簡潔'} / 想定視聴者: {genre.get('audience','')}
テーマ: {topic['title']} / 独自の切り口: {topic.get('angle','')}{news_note(topic)}
構成: {structure} = {STRUCTURES[structure]}。冒頭0〜3秒は強いフック。最後は余韻のあるまとめ（収益化や再生数を保証する表現は禁止）。
禁止: 資料の丸写し・他者の文章の転載・出典のない数値や引用の創作・断定できない内容の断定。不確かな点は「〜と言われています」「〜という説があります」と書く。
【調査資料(これ以外の事実を足さない)】
{material or '（資料なし: 一般的に確立した事実のみ）'}
【情報源】
{src}
{('【修正指示】' + revise) if revise else ''}
出力JSON: {{"title":"","title_emphasis":"タイトルの中で一番目立たせたい語(タイトルに含まれる文字列そのまま・2〜8字)","hook":"","scenes":[{{"narration":"1〜2文","on_screen":{{"headline":"12字以内","sub":"","number":"","unit":"","bullets":[],"label":""}},
"visual":{{"type":"ai|stock|motion","query":"英語の検索語","prompt":"英語の映像プロンプト(単一の連続ショット/文字や会話なし)"}},"importance":0-1,"emphasis":["強調語"],"sfx":"none|reveal|question|shock|funny|tension|sad","fact_refs":["資料の根拠となる一文"]}}],
"caption":"投稿用キャプション","hashtags":["#",""],"facts":[{{"claim":"","source_url":""}}],"thumb":{{"expr":"サムネのメインキャラの表情(内容に合うもの: surprise|smile|smug|panic|confused|serious|sad|angry|cry|depressed|mock)","expr_b":"2人目がいる時の反応の表情(同じ候補から)","pose":"サムネのメインキャラのポーズ・動き(英語で短く。例: pointing at the viewer with a shocked face)","pose_b":"2人目のポーズ(英語で短く)","scene":"サムネの背景に描く、内容が一目で分かる具体的な場面や小道具(英語で短く。文字は入れない。ホラー・都市伝説なら話の舞台そのもの: 夜・雨・霧などの雰囲気と、謎を示す見どころ1つ)","text":"サムネに大きく載せる短い言葉(動画の言語で。日本語は4〜9字・外国語は2〜4語。タイトルの丸写しではなく一番気になる点を一撃で。例: 存在しない駅 / THIS STATION DOESN'T EXIST)","sub":"その下の小見出し(任意・短く。例: きさらぎ駅)","em":"text の中で赤や黄色で強調する語(textの一部)","fx":"文字の質感(任意): default|claw(白文字に赤い獣の爪痕。怪物・獣・襲撃)|blood(血の色で垂れる文字。呪い・血・怨念)|grunge(かすれた白+赤。事件・怪人)|metal(鈍い光沢の金属。廃墟・機械・事故・刃物)|gloss_black(光沢の黒文字+赤縁)|toxic(緑。毒・植物・菌・樹海)|deep(青黒。海・水・空)","shot":"サムネの絵の撮り方(任意): scene(場面全体)|immersive(キャラが場面の中で動く臨場感)|closeup(表情のアップ)","censor":["サムネで伏字(ペンで塗りつぶし)にする過激な語(任意。殺・死は自動)"]}},"bgm_mood":"calm|upbeat|tense|cinematic"}}
【テンポ(最重要)】{TEMPO}
【冒頭フック(最重要)】hook は動画の0秒目、タイトル画面と同時にメインの声で読み上げる一言。15字以内・1.5秒で言い切れる長さ。問い/意外な事実/否定/数字/「〇〇な人は損してる」のような、続きを見ずにいられない言葉。タイトルの言い換えや挨拶は禁止。本編の最初の1文はhookの直後に続くので、hookと同じことを繰り返さない。
【口調】{SPEECH[speech_of(genre)] if code == "ja" else "その言語のネイティブが友達に話すような自然で歯切れの良い話し言葉。"}{L.instruction(code)}
【AIっぽさを消す】抽象的なまとめ・教訓・「〜と言えるでしょう」「〜が重要です」「いかがでしたか」は書かない。身近な具体例・場面・意外な一点に絞って語る。全シーンが同じ長さ・同じ型の文にならないようにする。
【タイトル】title は YouTube ショートで実際にクリックされる言い方: 32字以内、気になる言葉を前半に、結論は伏せる(疑問・意外性・数字・「実は」)。「徹底解説」「完全ガイド」「〜の秘密」「〜とは？」の決まり文句と【】の多用は避ける。誇張・嘘の釣りは禁止。
scenesは{k}個前後(1シーン{n // k}字前後)、ナレーションは自然な話し言葉。sfx(効果音)は場面の感情に本当に合う時だけ付け、半分以上のシーンは none にする(鳴らしすぎない)。on_screenの数値は資料にあるものだけ。AI映像(type=ai)は最も重要な1〜2シーンのみ。"""

THREAD_CHARS_PER_SEC = 7.2      # まとめ動画は少し速めに読む

def build_thread_prompt(topic: dict, genre: dict, target_sec: int, material: str, sources: list[dict], revise: str = "", cast: list[dict] | None = None, relation: dict | None = None) -> str:
    from . import lang as L
    n = int(target_sec * (THREAD_CHARS_PER_SEC if L.of(genre) == "ja" else L.cps(L.of(genre)))); src = "\n".join(f"- {s['title']} {s['url']}" for s in sources) or "（情報源なし）"
    import hashlib
    PLAYFUL = ("- この動画では、住人が「ｗ」を付けながら少しふざけるレス(茶化し・どうでもいいボケ・関係ない自分語りをして突っ込まれる等)を1〜3個混ぜる。本筋の流れは壊さない。"
               if int(hashlib.md5(topic.get("title", "").encode()).hexdigest(), 16) % 10 < 6 else "- この動画は、ふざけるレスは入れず、テンポよく本筋で進める(草・ワロタ程度の反応はあってよい)。")    # 動画によって入れる/入れない
    chara = ""; chara_json = ""
    if cast:
        who = " / ".join(f"{m['role']}=「{m['name']}」(口調: {m.get('personality') or '自然な話し言葉'})" for m in cast)
        r = relation or {}; rel = (f" 関係性: {r['cast_relation']}。" if r.get("cast_relation") else "") + (f" AはBを「{r['cast_call_ab']}」と呼ぶ。" if r.get("cast_call_ab") else "") + (f" BはAを「{r['cast_call_ba']}」と呼ぶ。" if r.get("cast_call_ba") else "")
        chara = (f"\n【キャラクター】{who}。{rel}このスレを一緒に読んでいる実況役。各ビューの最後のレス(落ち)の直後に、キャラの短い掛け合い(chara: 2〜3セリフ、各25字以内)を入れる。"
                 "最後のビュー(動画全体の落ち)の後は、キャラが大きくリアクションする(驚き・爆笑・ツッコミなど。2〜4セリフ)。キャラのセリフはスレの内容への感想・ツッコミで、スレの説明の繰り返しはしない。"
                 + ("1人だけなので speaker は全部 A。" if len(cast) == 1 else ""))
        chara_json = ',"chara":[{"speaker":"A|B","text":"","emotion":"neutral|smile|surprise|confused|angry|sad|panic|smug|mock"}]'
    return f"""2ちゃんねる(5ちゃんねる)の「まとめ動画」風の台本を、日本語で創作してください。実在のスレッドの転載ではなく、この動画のためのオリジナルの架空スレッドです。
テーマ: {topic['title']} / 切り口: {topic.get('angle','')} / ジャンル: {genre['name']} / 雰囲気: {genre.get('tone') or '軽快で笑える、ときどき鋭いツッコミ'}{news_note(topic)}
目標尺{target_sec}秒、全レスの本文合計およそ{n}文字(±12%)。{chara}
構成: スレを3〜6個の「ビュー」(1画面に表示するレスのまとまり。各3〜5レス)に分ける。
- 各ビューの最後のレスは、そのビューの話の落ち(ひとボケ・意外な一言・鋭いツッコミ)にする。
- 動画の最後のレスは、動画全体で一番の落ち(一番の驚き・笑い・きれいな締め)にする。
- 「オチ」「小オチ」「大オチ」「ボケ」「ツッコミ」などの構成の言葉や【】のラベルは、本文・スレタイ・タイトルに絶対に書かない(どれが落ちかは ochi 欄だけで示す)。
【本物のスレっぽさ(最重要)】
- 1(イッチ)が具体的な体験・疑問・報告でスレを立てる(「〜について語ろう」「〜を解説する」のような宣言・司会進行はしない)。イッチは質問に答える形で情報を小出しにし、途中でも登場する。
- 住人は性格がバラバラ: 知ったかぶり・すぐ茶化す奴・冷静に訂正する奴・脱線する奴・イッチを疑う奴など。全員が同意して褒め合う流れ、教科書的な説明、まとめ・教訓・「勉強になった」で終わる流れは禁止。
- レスの長さはバラバラにする(一言レスと数行レスが混ざる)。誤解→訂正、煽り→反論、脱線→戻る、のような生きた流れを作る。
- なんJ(なんでも実況J)の口調で書く。関西弁まじりのくだけた書き言葉が基本: 「〜やで」「〜やろ」「〜やん」「〜ンゴ」「せやな」「ほんまか？」「ええやん」「〜で草」「〜すこ」「ぐう〇〇」「なお〜」「あっ…(察し)」「これもうわかんねぇな」「はえ〜すっごい」「〜定期」「悲しいなぁ」「あほくさ」「やめたれｗ」「イッチ有能」「続けて」「はよ」「ワロタ」「ニキ」「ワイ」「ファッ!?」「ガチ？」「ソースは？」など。
  決まり文句を毎レスに詰め込まず、普通の雑談文の中に自然に混ぜる(1レスに1つまで)。丁寧語(です・ます)・「〜でしょう」「〜ですね」・説明口調・絵文字は使わない。差別語・ネットスラングでも人を傷つける言葉は使わない。
- 感情を乗せる: 驚き・呆れ・興奮・ツッコミが伝わるように、感嘆詞(ファッ!?・は？・えぇ…・ヒェッ・マジかよ・うおおお・あっ…)や「！」「？」「…」、文末の「ｗ」「ｗｗｗ」「草」を適度に付ける(全レスではなく、3〜4割程度)。
- 「。」はほぼ使わない(掲示板では文末に句点を付けない。文の区切りは改行か読点・スペース)。説明っぽく整った文にしない。
- 面白い流れの直後には、「草」「ワロタ」「くっさｗ」「ｗｗｗｗ」だけの一言レスを1〜3個続けて挟むことがある(毎回ではなく、動画全体で1〜2か所。kind は aizuchi)。
- 差別・誹謗中傷・下品すぎる表現・実在の個人や団体への攻撃は禁止。
{PLAYFUL}
【日時】スレの日時は表示用に別で決めるので、本文に今日の日付や「2026年」など制作時を示す言葉は書かない。
内容が特定の日時に関わる時だけ(実況・事件当日・年末年始・季節行事など) thread_date に半年以上前の過去の日時(YYYY-MM-DD HH:MM)を入れ、本文の時刻・曜日・季節の話題がそれと矛盾しないようにする(レスはスレ立てから数分〜数十分の間に進む)。関係ない時は thread_date を空にする。
事実を語るレスは調査資料の範囲だけで書く(数値や固有名詞を創作しない)。不確かな話は「〜らしい」「ソースは?」のように掲示板らしく扱う。
安価(>>番号)で前のレスに返信してよい。1レスは1〜3文、長くても60字程度。番号(no)はスレ全体の通し番号(途中が飛んでもよい)。
【タイトル】title は YouTube で実際によく見る「まとめ動画」風: 【悲報】【朗報】【衝撃】【画像あり】などの隅付き括弧で始め、スレタイを活かして続きが気になる言い方に(40字以内、末尾にｗｗｗ可)。結論は書かない。誇張しすぎ・嘘の釣りは禁止。
【調査資料】
{material or '（資料なし: 一般常識の範囲のみ）'}
【情報源】
{src}
{('【修正指示】' + revise) if revise else ''}
出力JSON: {{"title":"動画タイトル","title_emphasis":"タイトルの中で一番目立たせたい語(タイトルに含まれる文字列そのまま・2〜8字)","thread_title":"スレタイ(イッチが立てた題名。掲示板らしく)","thread_date":"","hook":"0秒目に読み上げる15字以内の一言(なんJ口調でよい)",
"views":[{{"posts":[{{"no":1,"poster":"イッチ|A|B|C|D|E|F","text":"本文","style":"normal|big|red|blue","reply_to":[],"ochi":"none|small|big","kind":"normal|aizuchi"}}]{chara_json}}}],
"caption":"投稿用キャプション","hashtags":["#"],"facts":[{{"claim":"","source_url":""}}],"thumb":{{"expr":"サムネのメインキャラの表情(内容に合うもの: surprise|smile|smug|panic|confused|serious|sad|angry|cry|depressed|mock)","expr_b":"2人目がいる時の反応の表情(同じ候補から)","pose":"サムネのメインキャラのポーズ・動き(英語で短く。例: pointing at the viewer with a shocked face)","pose_b":"2人目のポーズ(英語で短く)","scene":"サムネの背景に描く、内容が一目で分かる具体的な場面や小道具(英語で短く。文字は入れない。ホラー・都市伝説なら話の舞台そのもの: 夜・雨・霧などの雰囲気と、謎を示す見どころ1つ)","text":"サムネに大きく載せる短い言葉(動画の言語で。日本語は4〜9字・外国語は2〜4語。タイトルの丸写しではなく一番気になる点を一撃で。例: 存在しない駅 / THIS STATION DOESN'T EXIST)","sub":"その下の小見出し(任意・短く。例: きさらぎ駅)","em":"text の中で赤や黄色で強調する語(textの一部)","fx":"文字の質感(任意): default|claw(白文字に赤い獣の爪痕。怪物・獣・襲撃)|blood(血の色で垂れる文字。呪い・血・怨念)|grunge(かすれた白+赤。事件・怪人)|metal(鈍い光沢の金属。廃墟・機械・事故・刃物)|gloss_black(光沢の黒文字+赤縁)|toxic(緑。毒・植物・菌・樹海)|deep(青黒。海・水・空)","shot":"サムネの絵の撮り方(任意): scene(場面全体)|immersive(キャラが場面の中で動く臨場感)|closeup(表情のアップ)","censor":["サムネで伏字(ペンで塗りつぶし)にする過激な語(任意。殺・死は自動)"]}},"bgm_mood":"calm|upbeat|tense|cinematic"}}
【テンポ(最重要)】{TEMPO_THREAD}
【冒頭フック(最重要)】hook は動画の0秒目、タイトル画面と同時にメインの声で読み上げる一言。15字以内・1.5秒で言い切れる長さ。問い/意外な事実/否定/数字/「〇〇な人は損してる」のような、続きを見ずにいられない言葉。タイトルの言い換えや挨拶は禁止。本編の最初の1文はhookの直後に続くので、hookと同じことを繰り返さない。
style: 落ちのレスや驚きのレスは big / red / blue で目立たせる。それ以外は normal。posterは同じ人なら同じ記号。"""

_LABEL = re.compile(r"[【\[（(＜<]\s*(?:小|中|大|ミニ|最終|真の)?\s*オチ\s*[】\]）)＞>]\s*[:：]?\s*|^\s*(?:小|中|大|ミニ|最終|真の)\s*オチ\s*[:：]\s*|^\s*オチ\s*[:：]\s*|[【\[（(](?:ボケ|ツッコミ|フリ|振り|伏線|回収|起|承|転|結)[】\]）)]\s*")
def strip_labels(t: str) -> str:
    """台本の構成ラベル(【小オチ】・大オチ: 等)が本文に混ざったら消す(画面・読み上げに出さない)。「オチ」を含む普通の言葉(落ち着く等)は消さない。"""
    return re.sub(r"\s{2,}", " ", _LABEL.sub("", t or "")).strip()

def board_text(t: str) -> str:
    """レスの表示用: 掲示板では「。」をほぼ使わない。文末の「。」は消し、途中の「。」は改行にする(読み上げ用の文は別に持つ)。"""
    t = re.sub(r"。+(?=[ｗw草!！?？…」』)）]*$)", "", t.strip())
    t = re.sub(r"。+\s*", "\n", t).strip()
    return re.sub(r"\n{2,}", "\n", t)

def thread_to_scenes(s: dict, roles: list[str] | None = None) -> list[str]:
    """スレッド台本 → シーン列。1レス=1シーン、各ビューの後にキャラの掛け合い(1セリフ=1シーン)。
    各ビューの最後のレスを小オチ、最後のビューの最後を大オチとして扱う(強調表示・効果音)。"""
    import hashlib
    views = [v for v in (s.get("views") or []) if isinstance(v, dict) and v.get("posts")]
    if not views and s.get("posts"):                                   # 旧形式(ビュー分け無し)は4レスずつに分ける
        ps = s["posts"]; views = [{"posts": ps[i:i + 4]} for i in range(0, len(ps), 4)]
    posts_total = sum(len([p for p in v["posts"] if isinstance(p, dict) and (p.get("text") or "").strip()]) for v in views)
    if not 8 <= posts_total <= 40: return [f"レス数が不正({posts_total})"]
    if not 2 <= len(views) <= 8: return [f"ビュー数が不正({len(views)})"]
    def pid(poster: str) -> str: return hashlib.md5(f"{s.get('thread_title')}:{poster}".encode()).hexdigest()[:8]
    scenes, no, errs = [], 0, []
    for vi, v in enumerate(views):
        posts = [p for p in v["posts"] if isinstance(p, dict) and (p.get("text") or "").strip()]; last_view = vi == len(views) - 1
        for pi, p in enumerate(posts):
            no += 1; poster = str(p.get("poster") or ("イッチ" if no == 1 else "A")); text = board_text(strip_labels(p["text"]) or p["text"].strip()) or p["text"].strip()
            spoken = text.replace("\n", "。")
            ochi = "big" if (last_view and pi == len(posts) - 1) else "small" if pi == len(posts) - 1 else "none"
            style = p.get("style") or "normal"
            if ochi == "big": style = "big" if style == "normal" else style
            elif ochi == "small" and style == "normal": style = "red"
            aizuchi = ochi == "none" and (p.get("kind") == "aizuchi" or len(re.sub(r"[。、！？!?ｗw\s]", "", text)) <= 8)     # 短い相づち・反応レス
            scenes.append({"narration": spoken if re.search(r"[。！？!?ｗw草…]$", spoken) else spoken + "。", "lines": [{"speaker": poster, "text": spoken, "emotion": "neutral", "aizuchi": aizuchi}],
                           "on_screen": {"post": {"no": int(p.get("no") or no), "name": "イッチ" if poster == "イッチ" else "名無しさん", "id": pid(poster), "text": text, "style": style,
                                                  "reply_to": [int(x) for x in (p.get("reply_to") or []) if str(x).isdigit()], "op": poster == "イッチ", "ochi": ochi, "aizuchi": aizuchi}, "view": vi,
                                         "thread_title": s.get("thread_title") or s.get("title"), "thread_date": s.get("thread_date") or ""},
                           "visual": {"type": "motion"}, "importance": 0.4, "emphasis": [], "sfx": "shock" if ochi == "big" else "reveal" if ochi == "small" else "none" if aizuchi else "funny", "char_visible": True})
        if roles:
            lines = [l for l in (v.get("chara") or []) if isinstance(l, dict) and (l.get("text") or "").strip()]
            if not lines: errs.append(f"ビュー{vi + 1}のキャラの掛け合い(chara)が無い"); continue
            for l in lines[:4]:
                sp = l.get("speaker") if l.get("speaker") in roles else roles[0]; t = strip_labels(l["text"]) or l["text"].strip()
                scenes.append({"narration": t if re.search(r"[。！？!?ｗw草]$", t) else t + "。", "lines": [{"speaker": f"char_{sp}", "text": t, "emotion": l.get("emotion") or ("surprise" if last_view else "smile")}],
                               "on_screen": {"chara_view": vi, "thread_title": s.get("thread_title") or s.get("title")}, "visual": {"type": "motion"}, "importance": 0.3, "emphasis": [],
                               "sfx": "none", "char_visible": True, "emotion": l.get("emotion") or ("surprise" if last_view else "smile"), "gesture": "surprise" if last_view else "explain"})
    for k in ("title", "thread_title"):
        if s.get(k): s[k] = strip_labels(s[k])
    s["scenes"] = scenes; s["format"] = "thread"; return errs

def _txt(v) -> str:
    """AIが文字列の所に辞書・配列・数値を入れてきても文字列にする。"""
    if v is None: return ""
    if isinstance(v, str): return v
    if isinstance(v, (int, float)): return str(v)
    if isinstance(v, dict):
        for k in ("text", "content", "narration", "line", "value", "title", "body"):
            if isinstance(v.get(k), (str, list, dict)): return _txt(v[k])
        return "".join(_txt(x) for x in v.values() if isinstance(x, (str, list)))
    if isinstance(v, (list, tuple)): return "".join(_txt(x) for x in v)
    return str(v)

def coerce_script(s) -> dict:
    """台本JSONの型をそろえる(AIの出力の型崩れで処理が止まらないように)。中身は変えない。"""
    if not isinstance(s, dict): s = {"scenes": s if isinstance(s, list) else []}
    for k in ("title", "hook", "narration", "caption", "title_ja", "summary_ja", "title_emphasis", "bgm_mood", "thread_title", "format"):
        if k in s and not isinstance(s[k], str): s[k] = _txt(s[k])
    h = s.get("hashtags")
    if isinstance(h, str): s["hashtags"] = [x for x in re.split(r"[\s,、]+", h) if x]
    elif isinstance(h, list): s["hashtags"] = [_txt(x) for x in h if _txt(x)]
    elif h is not None: s["hashtags"] = []
    for k in ("thumb",):
        if k in s and not isinstance(s[k], dict): s[k] = {}
    if "facts" in s and not isinstance(s["facts"], list): s["facts"] = []
    sc = s.get("scenes")
    if isinstance(sc, dict): sc = [v for v in sc.values() if isinstance(v, dict)] or list(sc.values())
    if not isinstance(sc, list): sc = []
    out = []
    for x in sc:
        if isinstance(x, str): x = {"narration": x}
        if not isinstance(x, dict): continue
        for k in ("narration", "emotion", "speaker", "text", "hook", "bgm_mood", "title_emphasis"):
            if k in x and not isinstance(x[k], str): x[k] = _txt(x[k])
        if "lines" in x:
            ls = x["lines"] if isinstance(x["lines"], list) else ([x["lines"]] if x["lines"] else [])
            x["lines"] = [({"text": l} if isinstance(l, str) else {**l, "text": _txt(l.get("text") if "text" in l else l), **{k: _txt(l[k]) for k in ("speaker", "emotion") if k in l}}) for l in ls if isinstance(l, (str, dict))]
        if not x.get("narration") and x.get("lines"): x["narration"] = "".join(l.get("text", "") for l in x["lines"])
        x.setdefault("narration", "")
        if "visual" in x and not isinstance(x["visual"], dict): x["visual"] = {"type": "stock", "query": _txt(x["visual"])}
        if isinstance(x.get("visual"), dict) and x["visual"].get("type") not in ("ai", "stock", "motion"):        # 「video」「image」など想定外の種類は素材検索に
            x["visual"] = {**x["visual"], "type": "stock", "query": _txt(x["visual"].get("query") or x["visual"].get("prompt") or x.get("narration", ""))[:80]}
        if "on_screen" in x and not isinstance(x["on_screen"], dict): x["on_screen"] = {"headline": _txt(x["on_screen"])} if _txt(x["on_screen"]) else {}
        if "importance" in x:
            try: x["importance"] = float(x["importance"])
            except (TypeError, ValueError): x["importance"] = 0.5
        out.append(x)
    s["scenes"] = out
    if "views" in s:                                                            # まとめ風の素の形
        vs = s["views"] if isinstance(s["views"], list) else []
        s["views"] = [{**v, "posts": [p if isinstance(p, dict) else {"text": _txt(p)} for p in (v.get("posts") if isinstance(v.get("posts"), list) else [])],
                       "chara": [c if isinstance(c, dict) else {"text": _txt(c)} for c in (v.get("chara") if isinstance(v.get("chara"), list) else [])]} for v in vs if isinstance(v, dict)]
        for v in s["views"]:
            for p in v["posts"] + v["chara"]:
                for k in ("text", "poster", "speaker", "emotion"):
                    if k in p and not isinstance(p[k], str): p[k] = _txt(p[k])
    return s

_JA_HEDGE = re.compile(r"\s*(と言われています|と言われている|という説があります|という説もあります|という話もあります|とされています|らしいです)[。．]?")
_JA_CHARS = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]+")

def _clean_text(t: str) -> str:
    t = _JA_HEDGE.sub("", t or "")
    t = t.replace("。", ". ").replace("、", ", ").replace("！", "! ").replace("？", "? ").replace("「", '"').replace("」", '"')
    t = _JA_CHARS.sub("", t)
    t = re.sub(r"\s+([.,!?])", r"\1", t); t = re.sub(r"([.!?])\s*\.+", r"\1", t)
    t = re.sub(r"([.!?])(?=[A-Z\"])", r"\1 ", t)
    return re.sub(r"\s{2,}", " ", t).strip()

def clean_foreign(s: dict, code: str) -> dict:
    """外国語の台本に日本語(決まり文句・句読点・かな漢字)が混ざっていたら取り除く。日本語の台本は何もしない。"""
    if code == "ja": return s
    for x in s.get("scenes") or []:
        if x.get("narration"): x["narration"] = _clean_text(x["narration"])
        for l in x.get("lines") or []:
            if l.get("text"): l["text"] = _clean_text(l["text"])
        os_ = x.get("on_screen") or {}
        for k in ("headline", "sub", "label"):
            if isinstance(os_.get(k), str): os_[k] = _clean_text(os_[k])
    for k in ("hook", "caption"):
        if isinstance(s.get(k), str): s[k] = _clean_text(s[k])
    s["narration"] = " ".join(x.get("narration", "") for x in s.get("scenes") or [])
    return s

def autofix(s: dict, topic: dict) -> list[str]:
    """機械的に直せる問題はAIに書き直させずにその場で直す。直した内容を返す。"""
    fixed = []; sc = s.get("scenes") or []
    t = (s.get("title") or "").strip()
    if not t: s["title"] = (topic.get("title") or "")[:60]; fixed.append("タイトルを企画名で補完")
    elif len(t) > 60: s["title"] = t[:58].rstrip("、。・ ") + "…"; fixed.append("タイトルを60字に短縮")
    if sc and s.get("format") != "thread" and not any((x.get("on_screen") or {}).get("headline") for x in sc):
        sc[0].setdefault("on_screen", {})["headline"] = (s.get("hook") or s["title"])[:24]; fixed.append("冒頭に画面表示を追加")
    ai = [i for i, x in enumerate(sc) if (x.get("visual") or {}).get("type") == "ai"]
    for i in ai[3:]: sc[i]["visual"]["type"] = "stock"; fixed.append("AI映像を3つまでに")
    return fixed

SOFT = ("文字数が目標外", "scenes数が不正")

def soft_ok(errs: list[str], s: dict, target_sec: int, code: str = "ja") -> bool:
    """最後の手段: 直しきれなかったのが「長さ」だけで、大きく外れていなければ採用する(保留にして止めない)。"""
    if not errs or any(not e.startswith(SOFT) for e in errs): return False
    sc = s.get("scenes") or []; thread = s.get("format") == "thread"
    posts = [x for x in sc if (x.get("on_screen") or {}).get("post")] if thread else sc
    if not ((5 <= len(posts) <= 50) if thread else (3 <= len(sc) <= 22)): return False
    from . import lang as L
    n = len("".join(x.get("narration", "") for x in sc if not thread or (x.get("on_screen") or {}).get("post")))
    want = target_sec * ((THREAD_CHARS_PER_SEC if thread else CHARS_PER_SEC) if code == "ja" else L.cps(code))
    return 0.55 * want <= n <= 1.6 * want

def validate(s: dict, target_sec: int, code: str = "ja") -> list[str]:
    errs = []; sc = s.get("scenes") or []
    thread = s.get("format") == "thread"
    posts = [x for x in sc if (x.get("on_screen") or {}).get("post")] if thread else sc          # まとめ風: キャラの掛け合いのセリフは数えない(レスの数で判定)
    if not (8 <= len(posts) <= 40 and len(sc) <= 70 if thread else 5 <= len(sc) <= 16): errs.append(f"scenes数が不正({len(posts) if thread else len(sc)}{'レス' if thread else ''})")
    text = "".join(x.get("narration", "") for x in sc if not thread or (x.get("on_screen") or {}).get("post")); n = len(text)       # まとめ風はレス本文だけで数える
    from . import lang as L
    want = target_sec * ((THREAD_CHARS_PER_SEC if thread else CHARS_PER_SEC) if code == "ja" else L.cps(code))
    lo, hi = (0.75, 1.3) if thread else (0.8, 1.2)
    if not lo * want <= n <= hi * want: errs.append(f"文字数が目標外({n}字/目標{int(want)}字)")
    if not s.get("title") or len(s["title"]) > 60: errs.append("タイトルが不正")
    if not thread and not any((x.get("on_screen") or {}).get("headline") for x in sc): errs.append("画面表示が無い")
    if sum(1 for x in sc if (x.get("visual") or {}).get("type") == "ai") > 3: errs.append("AI映像シーンが多すぎる")
    return errs

def _sentences(t: str) -> list[str]:
    return [x for x in re.split(r"(?<=[。！？!?])", t or "") if x.strip()]

def tempo_issues(s: dict, speech: str = "desu", code: str = "ja") -> list[str]:
    """テンポの悪さを機械的に検出(長すぎる文・長すぎるシーン・つなぎ言葉・同じ語尾の連続・言い直し・弱い冒頭)。品質条件ではなく、直せる時だけ直す。"""
    sc = s.get("scenes") or []; thread = s.get("format") == "thread"; out = []
    if code != "ja":                                                           # 外国語: 日本語向けの文の長さ・語尾の検査はしない(フックだけ確認)
        hk = (s.get("hook") or "").strip()
        if not hk: out.append("hook(0秒目に読み上げる短い一言)が無い")
        elif len(hk.split()) > 9: out.append(f"hookが長い({len(hk.split())}語。1.5秒で言い切れる7語以内に)")
        return out
    texts = [x.get("narration", "") for x in sc if not thread or (x.get("on_screen") or {}).get("post")]
    sents = [y.strip() for t in texts for y in _sentences(t)]
    lim = 60 if thread else 40
    long_ = [y for y in sents if len(y) > lim]
    if long_: out.append(f"長すぎる文が{len(long_)}個(1文{lim}字以内に。例: {long_[0][:30]}…)")
    if not thread:
        avg = sum(map(len, texts)) / max(len(texts), 1); cap = max(50, avg * 1.6); big = [i + 1 for i, t in enumerate(texts) if len(t) > cap]
        if big: out.append(f"シーン{big}が他より長すぎる(1シーン{int(avg)}字前後にそろえ、長い所は分ける)")
        if sents and len(sents[0]) > 26: out.append(f"冒頭の1文が長い({len(sents[0])}字。20字以内の強い一言に)")
    else:
        pol = [t for t in texts if re.search(r"(です|ます|でした|ました|でしょう|ですね)[。！？!?ｗw]*$", t.strip())]
        if len(pol) > max(1, len(texts) * 0.12): out.append(f"丁寧語のレスが{len(pol)}個ある(なんJの口調に。例: {pol[0][:20]}…)")
        ochi = [x["on_screen"]["post"]["text"] for x in sc if (x.get("on_screen") or {}).get("post", {}).get("ochi") in ("small", "big")]
        lo = [t for t in ochi if len(t) > 35]
        if lo: out.append(f"オチのレスが長い({len(lo)}個。25字以内で切れ味よく)")
    fill = sorted({f for f in FILLERS if any(f in t for t in texts)})
    if fill: out.append(f"前置き・つなぎ言葉を削る: {fill}")
    polite = [bool(re.search(r"(です|ます|でした|ました|でしょう)[。！？!?]?$", y)) for y in sents]
    if thread: pass
    elif speech == "casual":
        if sum(polite) > max(1, len(sents) * 0.15): out.append("「です・ます」が混ざっている(くだけた話し言葉に統一)")
    else:
        run = 0
        for f in polite:
            run = run + 1 if f else 0
            if run >= 3: out.append("「です・ます」の語尾が3文以上続いている(体言止め・問いかけを混ぜる)"); break
    norm = [re.sub(r"[、。！？!?\s]", "", y) for y in sents]
    if len(set(norm)) < len(norm): out.append("同じ文を繰り返している")
    hk = (s.get("hook") or "").strip()
    if not hk: out.append("hook(0秒目に読み上げる15字以内の一言)が無い")
    elif len(hk) > 20: out.append(f"hookが長い({len(hk)}字。1.5秒で言い切れる15字以内に)")
    return out

def normalize_dialogue(s: dict, roles: list[str]) -> list[str]:
    """掛け合い台本を整える: 各sceneの lines を検証し、narration を lines から作り直す。"""
    errs = []; used = set()
    for i, sc in enumerate(s.get("scenes") or []):
        lines = [l for l in (sc.get("lines") or []) if isinstance(l, dict) and (l.get("text") or "").strip()]
        if not lines and (sc.get("narration") or "").strip():              # linesを付け忘れた時: ナレーションを文ごとに交互のセリフにして救う
            lines = [{"speaker": roles[(i + k) % len(roles)], "text": t, "emotion": sc.get("emotion") or "neutral"} for k, t in enumerate(_sentences(sc["narration"])) if t.strip()]
        for l in lines:
            l["speaker"] = l.get("speaker") if l.get("speaker") in roles else roles[0]; l["text"] = l["text"].strip(); used.add(l["speaker"])
        if not lines: errs.append(f"scene{i}にlinesが無い"); continue
        sc["lines"] = lines; sc["narration"] = "".join(l["text"] if re.search(r"[。！？!?]$", l["text"]) else l["text"] + "。" for l in lines)
    if len(used) < len(roles): errs.append("全員が話していない")
    return errs

def generate(llm, db: Repo, topic: dict, genre: dict, target_sec: int, material: str, sources: list[dict], structure: str, tries: int = 3, character: dict | None = None, cast: list[dict] | None = None,
             feedback: str = "", relation: dict | None = None, polish: bool = True) -> dict:
    """feedback: やり直しの原因(前回の確認待ち理由・品質検査の不合格項目)。同じ問題を繰り返さないよう最初から修正指示として渡す。"""
    from . import lang as L
    base_fix = f"前回の制作で次の問題がありました。原因を踏まえて、同じ問題が起きないように書き直してください: {feedback}" if feedback else ""
    try:
        from .growth import prompt_hint
        hint = prompt_hint(db, genre["id"]) if genre.get("id") else ""
    except Exception: hint = ""
    if hint: material = (material or "") + "\n" + hint.replace("企画", "台本")
    revise = base_fix; best = None; polished = not polish; errs_seen: list = []; last_soft = None          # polish=False: テンポの書き直しをしない(長編の章ごとの生成を速く)
    for _ in range(tries):
        thread = ((genre.get("style") or {}).get("format") == "thread")
        prompt = build_thread_prompt(topic, genre, target_sec, material, sources, revise, cast or ([{"role": "A", "name": character["name"], "personality": character.get("personality")}] if character else None), relation) if thread else build_prompt(topic, genre, structure, target_sec, material, sources, revise, character, cast, relation)
        s, meta = llm.json(prompt, think="medium", temperature=(0.9 if thread else 0.85) if best is None and not errs_seen else 0.6)
        if isinstance(s, dict) and not s.get("scenes"):                     # 別のキーに入れてくることがある({"script":{"scenes":[...]}} など)
            inner = next((v for v in s.values() if isinstance(v, dict) and v.get("scenes")), None)
            if inner: s = {**s, **inner}
        s = coerce_script(s)                                                    # 型崩れ(文字列の所に辞書・配列)をそろえる
        roles = [m["role"] for m in cast] if cast else (["A"] if character else None)
        errs = thread_to_scenes(s, roles) if thread else (normalize_dialogue(s, [m["role"] for m in cast]) if cast else [])
        s["_autofix"] = autofix(s, topic)                                       # 機械的に直せる所はその場で直す
        errs += validate(s, target_sec, L.of(genre))
        if errs and soft_ok(errs, s, target_sec, L.of(genre)) and (last_soft is None or len(errs) < len(last_soft[1])): last_soft = (s, errs)
        if not errs:
            s["structure"] = structure; s["narration"] = "".join(x.get("narration", "") for x in s["scenes"]); s["_provider"] = meta["provider"]
            tem = tempo_issues(s, speech_of(genre), L.of(genre)); s["tempo_issues"] = tem
            if best is None or len(tem) < len(best["tempo_issues"]): best = s
            if not thread:                                          # 編集者チェック(1回だけ): つかみ・資料との整合・重複・流れ・オチ・日本語を採点し、基準未満の所だけ直す
                return review(llm, best, topic, genre, material, target_sec, tem) if not polished else best
            if not tem or polished: return best                     # まとめ風: テンポの問題が無い/1回直した後は、良い方を採用(テンポだけで保留はしない)
            polished = True; revise = (base_fix + " / " if base_fix else "") + "内容はそのままで、テンポを良くして書き直してください: " + " / ".join(tem); continue
        if best: return best
        errs_seen.append({"errors": errs, "provider": meta.get("provider"), "scenes": len(s.get("scenes") or []), "keys": sorted(s)[:12]})
        revise = (base_fix + " / " if base_fix else "") + "前回の問題を直してください: " + " / ".join(errs) + f"。出力JSONの形式を厳守し、scenesは{'8〜40レス' if thread else '6〜12個'}・合計およそ{int(target_sec * (THREAD_CHARS_PER_SEC if thread else CHARS_PER_SEC))}文字にする。"
    if best: return best
    if last_soft:                                                               # 長さだけ少し外れた台本は採用(止めない)。尺は音声の速さ・最後の調整で吸収
        s, e2 = last_soft; s["structure"] = structure; s["narration"] = "".join(x.get("narration", "") for x in s["scenes"]); s["_provider"] = s.get("_provider") or "?"
        s["tempo_issues"] = tempo_issues(s, speech_of(genre), L.of(genre)); s["quality_notes"] = e2; return s
    raise HoldForReview("台本の品質条件を満たせませんでした", {"errors": errs, "tries": errs_seen})

REVIEW = """あなたは再生数の多いショート動画チャンネルの台本編集者です。次の台本を厳しく採点し、基準に届かない所だけ直してください。
【採点基準(各項目を満たさない所が問題)】
1. つかみ: hook と1つ目の場面で、続きを見ずにいられない疑問・意外性が1.5秒以内に出る。本題とずれていない
2. 正確さ: 【資料】に無い事実・数値・固有名詞を足していない。資料と食い違う所・言い過ぎの断定が無い
3. 密度: どの場面も新しい情報か感情の動きがある。同じ話の言い換え・水増し・前置きが無い
4. 流れ: 場面のつながり(なぜ→だから→ところが)が自然で、話が飛ばない
5. オチ: 最後に意外な結論・納得・余韻のどれかがある(説教・「いかがでしたか」は無し)
6. 日本語: 不自然な言い回し・誤字・読み間違えやすい語・長すぎる文が無い。話し言葉として自然
{tempo}
【資料】
{material}
【台本】
{script}
出力JSON: {{"score":1〜10の整数(8以上なら直さなくてよい),"problems":["具体的な問題(15字程度)"],"hook":"直した後のhook","scenes":[{{"narration":"直した後の文"{lines}}}]}}
scenesは元と同じ数・同じ順番で、全部の場面を書く(直さない場面はそのまま)。事実は【資料】の範囲だけ。文字数は元と大きく変えない(±10%)。"""

def review(llm, s: dict, topic: dict, genre: dict, material: str, target_sec: int, tempo: list[str]) -> dict:
    """編集者チェック。直した台本が形・長さの条件を満たす時だけ採用し、だめなら元の台本のまま(止めない)。"""
    from . import lang as L
    has_lines = any(x.get("lines") for x in s["scenes"])
    body = [{"i": i, "narration": x.get("narration", ""), **({"lines": x.get("lines")} if x.get("lines") else {})} for i, x in enumerate(s["scenes"])]
    try:
        r, meta = llm.json(REVIEW.format(tempo=("【機械で見つけたテンポの問題】" + " / ".join(tempo)) if tempo else "", material=(material or "（資料なし）")[:4000],
                                         script=json.dumps({"title": s.get("title"), "hook": s.get("hook"), "scenes": body}, ensure_ascii=False),
                                         lines=',"lines":[{"speaker":"A|B","text":"","emotion":""}]' if has_lines else ""), temperature=0.4, think="medium")
    except Exception as e:
        s["review"] = {"error": type(e).__name__}; return s
    r = r if isinstance(r, dict) else {}
    try: score = int(r.get("score") or 0)
    except (TypeError, ValueError): score = 0
    s["review"] = {"score": score, "problems": [_txt(x)[:60] for x in (r.get("problems") or [])][:8]}
    if score >= 8 or not r.get("scenes"): return s
    fixed = coerce_script({"scenes": r["scenes"]})["scenes"]
    if len(fixed) != len(s["scenes"]) or not all(x.get("narration") for x in fixed): return s
    cand = {**s, "scenes": [{**o, "narration": n["narration"], **({"lines": n["lines"]} if has_lines and n.get("lines") else {})} for o, n in zip(s["scenes"], fixed)]}
    if _txt(r.get("hook")).strip(): cand["hook"] = _txt(r["hook"]).strip()[:30]
    if validate(cand, target_sec, L.of(genre)): return s                         # 直したら条件を外れた: 元のまま
    cand["narration"] = "".join(x.get("narration", "") for x in cand["scenes"]); cand["tempo_issues"] = tempo_issues(cand, speech_of(genre), L.of(genre))
    cand["review"] = {**s["review"], "revised": True}; return cand

def ensure_thumb_text(llm, s: dict, genre: dict) -> dict:
    """サムネに大きく載せる短い一言が無ければ作る(台本のAIが付け忘れることがある)。だめなら題名から機械的に短くする。"""
    th = s.get("thumb") if isinstance(s.get("thumb"), dict) else {}; t = _txt(th.get("text")).strip()
    from . import lang as L
    ja = L.of(genre) == "ja"
    if t and (len(t) <= 14 if ja else len(t.split()) <= 5): s["thumb"] = th; return s
    try:
        r, _ = llm.json(f"""次の動画のサムネイルに大きく載せる文字を作ってください。題名の丸写しではなく、一番気になる点を一撃で。{'日本語は4〜9字' if ja else '2〜4語(動画の言語で)'}。
題名: {s.get('title')}\nつかみ: {s.get('hook')}
出力JSON: {{"text":"","sub":"小見出し(任意・短く)","em":"textの中で色を変えて強調する語(textの一部)"}}""", temperature=0.7, think="low")
        r = r if isinstance(r, dict) else {}
        if _txt(r.get("text")).strip(): th = {**th, "text": _txt(r["text"]).strip()[:20], "sub": _txt(r.get("sub")).strip()[:20], "em": _txt(r.get("em")).strip()[:12]}
    except Exception: pass
    if not _txt(th.get("text")).strip():
        from .thumbstyle import short_text
        th["text"] = short_text(s.get("title") or "")
    s["thumb"] = th; return s

def check_similarity(db: Repo, genre_id: str, script: dict, topic: dict, project_id: str, limit: float) -> dict:
    from .planner import _past
    past = [p for p in _past(db, genre_id) if p["id"] != project_id]
    sim = max_similarity({"title": script["title"], "text": script["narration"], "keywords": topic.get("keywords", []), "theme": None}, past)
    if sim["score"] >= limit: raise HoldForReview("過去動画との類似度が高すぎます（別企画で再生成してください）", sim)
    return sim
