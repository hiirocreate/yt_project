"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Field, SectionNav, StickySave, Spinner } from "./ui";
import { Icon } from "@/components/Icon";
import { LANGS } from "@/lib/lang";
import { TtsVoicePicker } from "./TtsVoicePicker";
import { TimesPicker } from "./TimesPicker";
import { VoicePicker } from "./VoicePicker";

export function NewGenre() {
  const r = useRouter(); const [name, setName] = useState(""); const [msg, setMsg] = useState("");
  return <form className="card p-3 flex gap-2 items-end" onSubmit={async (e) => { e.preventDefault(); if (!name.trim()) return; const slug = `g-${Date.now().toString(36)}`;
    const { data, error } = await supabaseBrowser().from("genres").insert({ slug, name: name.trim() }).select("id").single(); if (error) return setMsg("追加できませんでした"); r.push(`/genres/${data.id}`); }}>
    <div className="flex-1"><Field label="新しいジャンルを追加"><input className="inp" placeholder="ジャンル名" value={name} onChange={(e) => setName(e.target.value)} /></Field></div><button className="btn btn-acc">追加</button>{msg && <span className="text-xs text-amber-300">{msg}</span>}</form>;
}

const splitList = (s: string) => s.split(/[,\n、]/).map((x) => x.trim()).filter(Boolean);
/** 入力中の文字列はそのまま保持し（カンマが消えない）、配列だけを親へ返す */
function ListInput({ value, sep, onList }: { value: string[]; sep: string; onList: (v: string[]) => void }) {
  const [t, setT] = useState((value ?? []).join(sep));
  return <input className="inp" value={t} onChange={(e) => { setT(e.target.value); onList(splitList(e.target.value)); }} onBlur={() => setT((v) => splitList(v).join(sep))} />;
}

type G = Record<string, any>;
export function GenreForm({ g, characters, genres = [], channels = [] }: { g: G; characters: { id: string; name: string; genre_ids: string[] }[]; genres?: { id: string; name: string; shared: boolean }[]; channels?: { genre_id: string | null; platform: string; display_name: string }[] }) {
  const r = useRouter(); const [f, setF] = useState<G>(g); const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false); const set = (k: string, v: unknown) => setF((x) => ({ ...x, [k]: v }));
  const sub = (k: string, kk: string, v: unknown) => setF((x) => ({ ...x, [k]: { ...x[k], [kk]: v } }));
  const list = (s: string) => s.split(/[,\n、]/).map((x) => x.trim()).filter(Boolean);
  async function save() { setBusy(true); setMsg(""); try { await save1(); } catch { setMsg("保存できませんでした（通信エラー）"); } setBusy(false); }
  async function save1() {
    const sb = supabaseBrowser(); const { id, created_at, updated_at, ...patch } = f; void created_at; void updated_at;
    if (!(patch.post_times as string[] | undefined)?.length) return setMsg("投稿時刻を1つ以上選んでください");
    const { error } = await sb.from("genres").update(patch).eq("id", id); setMsg(error ? (/long_settings/.test(error.message) ? "保存できませんでした（Supabaseで 0006_long_videos.sql を実行してください）" : "保存できませんでした。入力内容を確認してください。") : "保存しました"); if (!error) r.refresh();
  }
  const archived = !!f.archived_at;
  const foreign = (f.language ?? "ja") !== "ja";                                   // 外国語チャンネル: 日本語専用の設定(VOICEVOX・です/ます・まとめ風)は出さない
  const owner = f.publish_genre_id ?? g.id; const used = channels.filter((c) => c.genre_id === owner);
  return <form id="genre-form" className="space-y-4" onSubmit={(e) => { e.preventDefault(); save(); }}>
    <SectionNav root="#genre-form" />
    <div className="card p-4 grid sm:grid-cols-2 gap-3"><h3 className="sm:col-span-2 font-bold">基本・企画</h3>
      {"language" in f ? <div className="sm:col-span-2 grid sm:grid-cols-2 gap-3 rounded-lg bg-[#0d1424] p-3">
        <Field label="動画の言語" hint="日本語以外にすると、企画・台本・画面の文字・字幕・タイトル・概要欄・ハッシュタグ・サムネをその言語で作ります。管理画面には日本語訳が付きます"><select className="inp" value={f.language ?? "ja"} onChange={(e) => set("language", e.target.value)}>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        {foreign && <p className="text-xs text-sky-200 self-end">この言語では、読み上げはGemini TTS（下の「ナレーション」で声を選択）、まとめ風(2ch・なんJ)と「です・ます」の設定は使いません。管理画面では日本語訳が付きます。</p>}
      </div> : <p className="sm:col-span-2 text-xs text-amber-300">外国語チャンネルを使うには、Supabaseで 0010_languages.sql を実行してください。</p>}<Field label="ジャンル名"><input className="inp" value={f.name} onChange={(e) => set("name", e.target.value)} required /></Field><Field label="チャンネル名"><input className="inp" value={f.channel_name ?? ""} onChange={(e) => set("channel_name", e.target.value)} /></Field>
      <div className="sm:col-span-2"><Field label="コンセプト"><textarea className="inp" rows={2} value={f.concept ?? ""} onChange={(e) => set("concept", e.target.value)} /></Field></div>
      <Field label="想定視聴者"><input className="inp" value={f.audience ?? ""} onChange={(e) => set("audience", e.target.value)} /></Field><Field label="台本の文体"><input className="inp" placeholder={foreign ? "例: 明るくテンポよく、友達に話すように（日本語で書いてOK。AIがその言語の文体にします）" : "例: 親しみやすく、ですます調"} value={f.tone ?? ""} onChange={(e) => set("tone", e.target.value)} /></Field>
      <div className="sm:col-span-2"><Field label="扱うテーマ（カンマ区切り）"><ListInput value={f.themes ?? []} sep="、" onList={(v) => set("themes", v)} /></Field></div>
      <div className="sm:col-span-2"><Field label="禁止テーマ（カンマ区切り）"><ListInput value={f.banned_topics ?? []} sep="、" onList={(v) => set("banned_topics", v)} /></Field></div></div>
    <div id="sec-news" className="card p-4 space-y-3 scroll-mt-4"><h3 className="font-bold">時事ネタ</h3>
      <p className="text-xs text-slate-400">制作のたびに、直近7日のニュースをGoogle検索つきのAIで確認して使います（事件・事故・訃報・個人を揶揄できる話題などは使いません）。</p>
      <Field label={`時事ネタをテーマにする回の割合: ${Math.round((Number(f.style?.news_ratio) || 0) * 100)}%`} hint="ショートのうち、この割合の回はニュースを題材にした企画にします。0%で使いません"><input type="range" min={0} max={0.5} step={0.05} className="w-full accent-[var(--acc)]" value={Number(f.style?.news_ratio) || 0} onChange={(e) => sub("style", "news_ratio", +e.target.value)} /></Field>
      <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.style?.news_weave} onChange={(e) => sub("style", "news_weave", e.target.checked)} /> それ以外の回も、関係する最近のニュースがあれば冒頭か締めで一言触れる</label></div>
    <div className="card p-4 grid grid-cols-2 gap-3"><h3 className="col-span-2 font-bold">本数・投稿時刻・事実確認</h3><Field label="月間の制作本数"><input className="inp" type="number" min={0} value={f.monthly_target} onChange={(e) => set("monthly_target", +e.target.value)} /></Field>
      <Field label="投稿のタイミング" hint="すぐ投稿: 完成したら1日の上限内ですぐ投稿（上限を超えた分は翌日以降の投稿時刻へ）"><select className="inp" value={f.style?.publish_mode ?? "now"} onChange={(e) => sub("style", "publish_mode", e.target.value)}><option value="now">完成したらすぐ投稿（おすすめ）</option><option value="schedule">下の投稿時刻に予約投稿</option></select></Field>
      <TimesPicker label={(f.style?.publish_mode ?? "now") === "now" ? "投稿時刻（上限を超えた分の予約に使用・日本時間）" : "投稿時刻（日本時間）"} value={f.post_times ?? []} onChange={(v) => set("post_times", v)} />
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.style?.use_trends !== false} onChange={(e) => sub("style", "use_trends", e.target.checked)} /> YouTubeで今伸びている類似動画を調べて企画に使う（直近14日・1日あたりの再生数順）</label>
      {f.style?.use_trends !== false && <Field label="伸びている動画を探すキーワード（任意・カンマ区切り・最大4つ）" hint="空欄ならジャンルのテーマ例で探します。例: 都市伝説, 怖い話, 心霊スポット"><input className="inp" value={(f.style?.trend_queries ?? []).join(", ")} onChange={(e) => sub("style", "trend_queries", e.target.value.split(/[,、]/).map((x: string) => x.trim()).filter(Boolean).slice(0, 4))} /></Field>}
      <label className="flex items-center gap-2 col-span-2"><input type="checkbox" checked={!!f.source_policy?.requires_sources} onChange={(e) => sub("source_policy", "requires_sources", e.target.checked)} /> 情報源が確認できない台本は保留する</label>
      <div className="col-span-2"><Field label="事実確認" hint="自動修正: 出典の無い数値や食い違う主張を自動で直し、直らない時だけ確認待ちにします。創作: 都市伝説・もしも話・まとめ風など作り話の動画向け(事実確認をしない)"><select className="inp" value={f.source_policy?.factcheck ?? (f.style?.format === "thread" ? "fiction" : "auto")} onChange={(e) => sub("source_policy", "factcheck", e.target.value)}>
        <option value="auto">自動修正(おすすめ)</option><option value="strict">厳しく(疑いがあれば確認待ち)</option><option value="fiction">創作・エンタメ(確認しない)</option></select></Field></div></div>
    <div className="card p-4 space-y-3"><h3 className="font-bold">投稿先チャンネル・再生リスト</h3>
      {!("publish_genre_id" in f) ? <p className="text-sm text-amber-300">この設定を使うには、Supabaseで 0009_shared_channel.sql を実行してください。</p> : <>
      <Field label="投稿先" hint="他のジャンルのチャンネルに投稿しても、企画・台本・キャラ・月の本数・分析・コメント返信はこのジャンルで別に管理します。投稿時刻は同じ媒体の他の投稿と重ならないように振り分けます"><select className="inp" value={f.publish_genre_id ?? ""} onChange={(e) => set("publish_genre_id", e.target.value || null)}>
        <option value="">このジャンルに連携したチャンネル</option>{genres.filter((o) => !o.shared || o.id === f.publish_genre_id).map((o) => <option key={o.id} value={o.id}>「{o.name}」のチャンネルを使う</option>)}</select></Field>
      <p className="text-xs text-slate-400">投稿先: {used.length ? used.map((c) => `${c.platform === "youtube" ? "YouTube" : "TikTok"}「${c.display_name}」`).join("・") : "接続済みのチャンネルがありません（設定 → チャンネル連携）"}</p>
      <label className="flex items-center gap-2"><input type="checkbox" checked={f.playlist !== false} onChange={(e) => set("playlist", e.target.checked)} /> このジャンルの動画を再生リストにまとめる（YouTube。「ジャンル名｜ショート」「｜ショート総集編」「｜横長」「｜横長総集編」の4つに分けて追加）</label>
      <p className="text-xs text-slate-500">設定 →「伸ばす機能」の「ジャンルごとの再生リストに自動で追加」がオフのときは、ここをオンにしても追加されません。</p></>}
    </div>
    {foreign ? <div className="card p-4 grid grid-cols-2 gap-3"><h3 className="col-span-2 font-bold">ナレーション（Gemini TTS・{LANGS[f.language] ?? f.language}）</h3>
      <div className="col-span-2"><span className="lbl">読み上げの声（Gemini TTS）</span><p className="text-xs text-slate-500 mb-1">キャラがいない動画のナレーションの声です。キャラごとの声はキャラクター画面で選べます。</p><TtsVoicePicker voice={f.voice?.tts_voice} style={f.voice?.tts_style} lang={f.language} onChange={(tv, ts) => setF((x) => ({ ...x, voice: { ...x.voice, tts_voice: tv, tts_style: ts } }))} /></div>
      {([["speed", "話速"], ["volume", "音量"], ["pause", "文の間(秒)"]] as const).map(([k, l]) => <Field key={k} label={l}><input className="inp" type="number" step="0.05" value={f.voice?.[k] ?? (k === "pause" ? 0.35 : 1)} onChange={(e) => sub("voice", k, +e.target.value)} /></Field>)}
      <p className="col-span-2 text-xs text-slate-400">概要欄には「Voice: AI (Google Gemini TTS)」と自動で入ります（VOICEVOXのクレジットは入りません）。</p></div>
    : <div className="card p-4 grid grid-cols-2 gap-3"><h3 className="col-span-2 font-bold">ナレーション（VOICEVOX）</h3>
      <div className="col-span-2"><span className="lbl">ナレーションの声</span><VoicePicker value={f.voice?.speaker ?? 3} onChange={(id, cr) => setF((x) => ({ ...x, voice: { ...x.voice, speaker: id, credit: cr } }))} /></div><Field label="クレジット表記" hint="声を選ぶと自動で入ります"><input className="inp" placeholder="VOICEVOX:ずんだもん" value={f.voice?.credit ?? ""} onChange={(e) => sub("voice", "credit", e.target.value)} /></Field>
      {([["speed", "話速"], ["pitch", "音高"], ["intonation", "抑揚"], ["volume", "音量"], ["pause", "文の間(秒)"]] as const).map(([k, l]) => <Field key={k} label={l}><input className="inp" type="number" step="0.05" value={f.voice?.[k] ?? 1} onChange={(e) => sub("voice", k, +e.target.value)} /></Field>)}</div>}
    <div className="card p-4 grid grid-cols-2 gap-3"><h3 className="col-span-2 font-bold">見た目</h3>
      <Field label="背景色(上)"><input className="inp" type="color" value={f.style?.bg?.[0] ?? "#0b1020"} onChange={(e) => sub("style", "bg", [e.target.value, f.style?.bg?.[1] ?? "#1d2b64"])} /></Field><Field label="背景色(下)"><input className="inp" type="color" value={f.style?.bg?.[1] ?? "#1d2b64"} onChange={(e) => sub("style", "bg", [f.style?.bg?.[0] ?? "#0b1020", e.target.value])} /></Field>
      <Field label="強調色"><input className="inp" type="color" value={f.style?.accent ?? "#ffcc33"} onChange={(e) => sub("style", "accent", e.target.value)} /></Field>
      <Field label="動画の形式" hint={foreign ? "外国語の動画は解説の構成で作ります(まとめ風は日本語だけ)" : "まとめ風: 2ch/5chのスレッド風(創作)。レスをカードで表示し、レスごとに声を変えて読み上げます"}><select className="inp" value={f.style?.format ?? "standard"} onChange={(e) => sub("style", "format", e.target.value)}><option value="standard">解説(標準)</option>{!foreign && <option value="thread">2chまとめ風(スレッド)</option>}</select></Field>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.style?.ai_thumb !== false} onChange={(e) => sub("style", "ai_thumb", e.target.checked)} /> サムネイルをAIで描く（最上位の画像AIが文字まで含めて仕上げ、文字は読み取って一字一句確認。登録キャラのまま内容に合う表情・ポーズ・背景で。AI予算を使用・確認に通らない時は従来の合成）</label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.style?.thumb_censor !== false} onChange={(e) => sub("style", "thumb_censor", e.target.checked)} /> サムネの過激な字（殺・死など）はペンで塗りつぶしたような伏字にする</label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.style?.title_intro !== false} onChange={(e) => sub("style", "title_intro", e.target.checked)} /> 動画の最初にタイトルを表示する（効果音つき）</label>
      <Field label="タイトル・サムネの雰囲気" hint="書体と色が変わります（強調する語だけ別の書体）"><select className="inp" value={f.style?.title_mood ?? ""} onChange={(e) => sub("style", "title_mood", e.target.value || undefined)}>
        <option value="">おまかせ（ジャンル・タイトルから自動）</option><option value="horror">ホラー（太い明朝＋赤）</option><option value="funny">面白い（極太ゴシック＋ポップ体）</option>{!foreign && <option value="thread">まとめ風（ポップ＋集中線）</option>}<option value="info">雑学・解説（極太ゴシック＋金の明朝）</option><option value="emotional">感動（明朝＋やわらかい光）</option></select></Field>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.style?.endcard !== false} onChange={(e) => sub("style", "endcard", e.target.checked)} /> 動画の最後に「高評価・チャンネル登録」を3秒表示する（読み上げなし・全動画共通）</label>
      {f.style?.title_intro !== false && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.style?.title_call !== false} onChange={(e) => sub("style", "title_call", e.target.checked)} /> タイトルをメインキャラの声で読み上げる（タイトルコール）</label>}
      {!foreign && f.style?.format !== "thread" && <Field label="口調" hint="台本・キャラのセリフの話し方"><select className="inp" value={f.style?.speech ?? "desu"} onChange={(e) => sub("style", "speech", e.target.value)}><option value="desu">です・ます(丁寧)</option><option value="casual">くだけた話し言葉(〜だよ・〜じゃん)</option></select></Field>}
      {!foreign && f.style?.format === "thread" && <><ThreadVoices mode={f.style?.thread_voice_mode ?? ((f.style?.thread_voices ?? []).length ? "manual" : "auto")} ids={f.style?.thread_voices ?? []} set={(k, v) => sub("style", k, v)} />
        <Field label="レスの日時" hint="制作した日時は使いません。内容が日時に関わる時は、その内容に合う過去の日時になります"><select className="inp" value={f.style?.thread_date ?? "past"} onChange={(e) => sub("style", "thread_date", e.target.value)}><option value="past">過去の日時を表示</option><option value="none">日時を表示しない</option></select></Field>
        <Field label="読み上げの速さ"><input className="inp" type="number" step="0.05" min={0.8} max={1.6} value={f.style?.thread_speed ?? 1.15} onChange={(e) => sub("style", "thread_speed", +e.target.value)} /></Field></>}
      <Field label="字幕デザイン"><select className="inp" value={f.subtitle?.preset ?? "pop"} onChange={(e) => sub("subtitle", "preset", e.target.value)}><option value="pop">ポップ</option><option value="clean">シンプル</option><option value="doc">ドキュメンタリー</option><option value="box">ボックス</option></select></Field>
      <Field label="BGMの雰囲気"><select className="inp" value={f.bgm?.mood ?? "calm"} onChange={(e) => sub("bgm", "mood", e.target.value)}><option value="calm">穏やか</option><option value="upbeat">明るい</option><option value="tense">緊張感</option><option value="cinematic">映画風</option></select></Field>
      <Field label="BGM音量"><input className="inp" type="number" step="0.01" min={0} max={0.5} value={f.bgm?.volume ?? 0.12} onChange={(e) => sub("bgm", "volume", +e.target.value)} /></Field></div>
    <LongSettings ls={f.long_settings ?? {}} set={(v) => set("long_settings", v)} foreign={foreign} />
    <div className="card p-4"><h3 className="font-bold mb-2">出演キャラクター</h3>{characters.length === 0 ? <p className="text-sm text-slate-400">キャラクターが未登録です（キャラクター画面で登録・承認すると、ここで割り当てられます）。</p> :
      characters.map((c) => <label key={c.id} className="flex items-center gap-2 py-1"><input type="checkbox" checked={c.genre_ids.includes(g.id)} onChange={async (e) => { const ids = e.target.checked ? [...c.genre_ids, g.id] : c.genre_ids.filter((x) => x !== g.id); c.genre_ids = ids; await supabaseBrowser().from("characters").update({ genre_ids: ids }).eq("id", c.id); r.refresh(); }} />{c.name}</label>)}</div>
    {(() => { const mine = characters.filter((c) => c.genre_ids.includes(g.id)); const st = f.style ?? {}; const lead = mine.find((c) => c.id === st.cast_lead_id) ?? mine[0]; const other = mine.find((c) => c.id !== lead?.id);
      return <div className="card p-4 space-y-3"><h3 className="font-bold">掛け合い（キャラ2体の関係性）</h3>
        {mine.length < 2 ? <p className="text-sm text-slate-400">このジャンルに2体以上のキャラクターを割り当てると設定できます（現在{mine.length}体）。</p> : <>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={(st.cast_max ?? 2) >= 2} onChange={(e) => sub("style", "cast_max", e.target.checked ? 2 : 1)} /> 2体で掛け合いをする（オフなら1体で解説）</label>
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="解説役（A）"><select className="inp" value={lead?.id ?? ""} onChange={(e) => sub("style", "cast_lead_id", e.target.value)}>{mine.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
          <Field label="聞き役（B）"><input className="inp" value={other?.name ?? ""} disabled /></Field>
          <Field label={`${lead?.name ?? "A"} → ${other?.name ?? "B"} の呼び方`}><input className="inp" placeholder="例: ずんだもん、後輩くん" value={st.cast_call_ab ?? ""} onChange={(e) => sub("style", "cast_call_ab", e.target.value)} /></Field>
          <Field label={`${other?.name ?? "B"} → ${lead?.name ?? "A"} の呼び方`}><input className="inp" placeholder="例: めたん先輩、先生" value={st.cast_call_ba ?? ""} onChange={(e) => sub("style", "cast_call_ba", e.target.value)} /></Field></div>
        <Field label="関係性・やり取りの雰囲気" hint="台本を書くAIに伝えます。例: 幼なじみ。Aは物知りで冷静、Bはおっちょこちょいで素直に驚く。Bがボケて、Aがやさしくツッコむ"><textarea className="inp" rows={3} value={st.cast_relation ?? ""} onChange={(e) => sub("style", "cast_relation", e.target.value)} /></Field></>}
      </div>; })()}
    <div className="flex flex-wrap gap-2 items-center">
      <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.enabled} onChange={(e) => set("enabled", e.target.checked)} /> 稼働させる</label>
      <button type="button" className="btn btn-danger ml-auto" onClick={async () => { if (!archived && !confirm("このジャンルをアーカイブしますか？過去の動画やデータは残ります。")) return;
        const { error } = await supabaseBrowser().from("genres").update({ archived_at: archived ? null : new Date().toISOString(), enabled: archived }).eq("id", g.id); if (!error) r.push("/genres"); }}>{archived ? "復元する" : "アーカイブ（削除せず停止）"}</button></div>
    <StickySave><button className="btn btn-acc inline-flex items-center gap-1.5 disabled:opacity-60" disabled={busy}>{busy ? <Spinner /> : <Icon name="save" />}保存</button>
      {msg && <p role="status" className={`flex items-center gap-1.5 text-sm ${msg === "保存しました" ? "text-emerald-300" : "text-rose-300"}`}><Icon name={msg === "保存しました" ? "check" : "x"} />{msg}</p>}</StickySave></form>;
}

const AUTO_DEFAULT = [3, 2, 8, 10];
/** まとめ風の声: 自動(キャラと被らない声を自動で割り当て) / 手動(イッチ・住人の声を名前で選ぶ)。内部では話者IDの配列を保存。 */
function ThreadVoices({ mode, ids, set }: { mode: string; ids: number[]; set: (k: string, v: unknown) => void }) {
  const list = ids.length ? ids : AUTO_DEFAULT; const put = (v: number[]) => set("thread_voices", v);
  return <div className="space-y-2">
    <span className="lbl">まとめ風の声の割り当て</span>
    <div className="flex gap-2">{[["auto", "自動"], ["manual", "手動で選ぶ"]].map(([k, l]) => <button key={k} type="button" className={`btn ${mode === k ? "btn-acc" : ""}`} onClick={() => { set("thread_voice_mode", k); if (k === "manual" && !ids.length) put(AUTO_DEFAULT); }}>{l}</button>)}</div>
    {mode === "auto" ? <p className="text-xs text-slate-400">男性の声を中心に（イッチは玄野武宏）、投稿者ごとにキャラと被らない声を自動で割り当てます。</p> : <>
      {list.map((id, i) => <div key={i} className="card p-2 space-y-1">
        <div className="flex items-center justify-between text-sm"><b>{i === 0 ? "イッチ(スレ主)" : `住人${i}`}</b>{i > 0 && list.length > 2 && <button type="button" className="text-xs underline text-slate-400" onClick={() => put(list.filter((_, j) => j !== i))}>削除</button>}</div>
        <VoicePicker value={id} onChange={(v) => put(list.map((x, j) => (j === i ? v : x)))} /></div>)}
      <button type="button" className="btn" onClick={() => put([...list, 2])}>＋ 住人の声を追加</button>
      <p className="text-xs text-slate-400">住人の声は、投稿者ごとに上から順に割り当て、足りなければ繰り返します。</p></>}
  </div>;
}

/** 横長の動画(ショートとは別の設定): 通常動画(8分以上)・ショートの総集編・通常動画のテーマ別総集編。 */
function LongSettings({ ls, set, foreign = false }: { ls: Record<string, any>; set: (v: Record<string, any>) => void; foreign?: boolean }) {
  const on = !!ls.enabled; const st = ls.style ?? {}; const u = (k: string, v: unknown) => set({ ...ls, [k]: v }); const us = (k: string, v: unknown) => set({ ...ls, style: { ...st, [k]: v } });
  const num = (k: string, label: string, def: number, min = 0, max = 30) => <Field label={label}><input className="inp" type="number" min={min} max={max} value={ls[k] ?? def} onChange={(e) => u(k, +e.target.value)} /></Field>;
  return <div className="card p-4 space-y-3"><h3 className="font-bold">通常動画・総集編（横長）</h3>
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={on} onChange={(e) => u("enabled", e.target.checked)} /> このジャンルで横長の動画も作る（同じチャンネルにYouTubeだけ投稿）</label>
    {on && <><div className="grid grid-cols-2 gap-3">
      {num("long_per_month", "通常動画（8分以上）の本数／月", 2)}{num("compilations_per_month", "ショートの総集編の本数／月", 1, 0, 4)}
      <Field label="通常動画の長さ（分）・最短"><input className="inp" type="number" min={8} max={20} value={Math.round((ls.min_sec ?? 480) / 60)} onChange={(e) => u("min_sec", Math.max(+e.target.value, 8) * 60)} /></Field>
      <Field label="通常動画の長さ（分）・最長"><input className="inp" type="number" min={8} max={20} value={Math.round((ls.max_sec ?? 660) / 60)} onChange={(e) => u("max_sec", Math.max(+e.target.value, 8) * 60)} /></Field>
      <TimesPicker label="横長の投稿時刻（日本時間）" hint="ショートとは別枠（1日1本まで）" value={ls.post_times ?? ["20:00"]} onChange={(v) => u("post_times", v)} max={4} />
      <Field label="通常動画の形式"><select className="inp" value={st.format ?? ""} onChange={(e) => us("format", e.target.value || undefined)}><option value="">ショートと同じ</option>{!foreign && <option value="thread">2chまとめ風</option>}<option value="narration">解説（ナレーション）</option></select></Field>
      {!foreign && <Field label="通常動画の口調"><select className="inp" value={st.speech ?? ""} onChange={(e) => us("speech", e.target.value || undefined)}><option value="">ショートと同じ</option><option value="desu">です・ます</option><option value="casual">くだけた話し言葉</option></select></Field>}
      <div className="col-span-2"><Field label="通常動画の文体・雰囲気（任意）"><input className="inp" value={ls.tone ?? ""} onChange={(e) => u("tone", e.target.value)} placeholder="例: じっくり深掘り、最後に意外な結論" /></Field></div></div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={ls.long_compilation !== false} onChange={(e) => u("long_compilation", e.target.checked)} /> 通常動画も月に1回、テーマごとに「●●総集編」にまとめる（前月分を月初に）</label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={ls.ai_thumbnail !== false} onChange={(e) => u("ai_thumbnail", e.target.checked)} /> サムネイルと最初のタイトル画面をAIイラストで作る（AI予算を使用・作れない時は本編の一コマ）</label>
      <p className="text-xs text-slate-500">総集編では各動画の最後の「高評価・チャンネル登録」画面を外し、最後に1回だけ入れます。概要欄には章（チャプター）が自動で入ります。</p></>}
  </div>;
}
