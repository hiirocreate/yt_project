"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { supabaseBrowser } from "@/lib/supabase/client";
import { ActionButton, api, Busy, Field } from "./ui";
import { Uploader, uploadToDrive } from "./Uploader";
import { VoicePicker } from "./VoicePicker";
import { Icon } from "@/components/Icon";
import { TtsVoicePicker } from "./TtsVoicePicker";

const GenrePicker = ({ genres, sel, setSel }: { genres: { id: string; name: string }[]; sel: string[]; setSel: (v: string[]) => void }) =>
  <div className="flex flex-wrap gap-2">{genres.map((g) => <button type="button" key={g.id} aria-pressed={sel.includes(g.id)} className={`btn ${sel.includes(g.id) ? "btn-acc" : ""}`} onClick={() => setSel(sel.includes(g.id) ? sel.filter((x) => x !== g.id) : [...sel, g.id])}>{g.name}</button>)}</div>;

/** 1画面でキャラクターを登録: 名前・使うチャンネル(ジャンル)・声・基本イラスト(・口を開けた差分)・権利確認 → 保存と同時にモデル化を開始。 */
export function NewCharacter({ genres }: { genres: { id: string; name: string }[] }) {
  const r = useRouter(); const [name, setName] = useState(""); const [yomi, setYomi] = useState(""); const [sel, setSel] = useState<string[]>([]); const [per, setPer] = useState(""); const [speaker, setSpeaker] = useState(3); const [credit, setCredit] = useState("VOICEVOX:ずんだもん");
  const [tts, setTts] = useState<{ v?: string; s?: string }>({}); const [files, setFiles] = useState<Record<string, File>>({}); const base = files.base ?? null; const [ok, setOk] = useState(false); const [auto, setAuto] = useState(true);
  const [busy, setBusy] = useState(false); const [step, setStep] = useState(""); const [msg, setMsg] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault(); if (!base) return setMsg("基本イラストを選んでください"); if (!ok) return setMsg("権利の確認にチェックしてください"); setBusy(true); setMsg("");
    try {
      setStep("キャラクターを登録中…"); const c = await api("/api/characters", "POST", { name, genre_ids: sel }); if (!c.ok) throw new Error(c.data?.message ?? "登録できませんでした"); const id = c.data.id as string;
      const sb = supabaseBrowser(); const { data: ch } = await sb.from("characters").select("code,voice").eq("id", id).single();
      await sb.from("characters").update({ personality: per, voice: { ...(ch?.voice ?? {}), speaker, credit, ...(yomi.trim() ? { reading: yomi.trim() } : {}), ...(tts.v ? { tts_voice: tts.v } : {}), ...(tts.s ? { tts_style: tts.s } : {}) } }).eq("id", id);
      const todo = [["base", base], ...Object.entries(files).filter(([k]) => k !== "base")].map(([k, f]) => [f, k]) as [File | null, string][]; let n = 0; const tot = todo.filter((x) => x[0]).length;
      for (const [f, label] of todo) { if (!f) continue; n++;
        setStep(`画像をアップロード中…（${n}/${tot}：${LABELS.find((q) => q[0] === label)?.[1] ?? label}）`); const u = await uploadToDrive(f, `06_Characters/${id}`);
        if (u.width && Math.min(u.width, u.height ?? 0) < 640) throw new Error("解像度が低すぎます（短辺640px以上の画像にしてください）");
        const { error } = await sb.from("character_assets").insert({ character_id: id, kind: label === "base" ? "original" : "variant", name: u.name, label, drive_file_id: u.id, sha256: u.sha256, width: u.width, height: u.height, source: "chatgpt", meta: { code: ch?.code } }); if (error) throw new Error("画像を登録できませんでした"); }
      await sb.from("character_rights").insert({ character_id: id, kind: "illustration", holder: "自作（ChatGPT生成）", license: "ChatGPT生成画像・商用利用可の範囲で使用", commercial_ok: true, originality_checked: true });
      if (auto) { setStep("モデル化を開始中…"); await api(`/api/characters/${id}/build`, "POST", {}); }
      r.push(`/characters/${id}`);
    } catch (err) { setMsg((err as Error).message); setBusy(false); setStep(""); }
  }
  return <form className="card p-4 space-y-4" onSubmit={submit}><h2 className="font-bold">＋ キャラクターを登録（この画面だけで完了）</h2>
    <Field label="名前"><input className="inp" value={name} onChange={(e) => setName(e.target.value)} required maxLength={40} /></Field>
    <Field label="名前の読み（ひらがな・任意）" hint="漢字の名前を正しく読み上げるために使います。例: 紫苑 → しおん"><input className="inp" value={yomi} onChange={(e) => setYomi(e.target.value)} maxLength={60} placeholder="しおん" /></Field>
    <div><span className="lbl">使うチャンネル（ジャンル）。複数選べます</span><GenrePicker genres={genres} sel={sel} setSel={setSel} /></div>
    <div><span className="lbl">イラスト（基本イラストは必須・正面・口を閉じた状態。差分は任意・あとから追加も可）</span><LocalSlots files={files} setFiles={setFiles} /></div>
    <div><span className="lbl">日本語の動画での声（VOICEVOX）</span><VoicePicker value={speaker} onChange={(id, cr) => { setSpeaker(id); setCredit(cr); }} /></div>
    <div><span className="lbl">外国語チャンネルでの声（Gemini TTS）</span><p className="text-xs text-slate-500 mb-1">英語などの外国語の動画に出る時の声です。あとからキャラクター画面でも変えられます。</p>
      <TtsVoicePicker voice={tts.v} style={tts.s} onChange={(v, st) => setTts({ v, s: st })} /></div>
    <Field label="口調・性格（台本に反映・任意）"><textarea className="inp" rows={2} value={per} onChange={(e) => setPer(e.target.value)} /></Field>
    <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={ok} onChange={(e) => setOk(e.target.checked)} /> 自作（ChatGPT生成）の画像で、既存キャラクター・著名人に似ておらず、商用利用できることを確認した</label>
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> 登録後すぐに自動でモデル化する</label>
    <button disabled={busy} className="btn btn-acc w-full disabled:opacity-60"><Busy on={busy}>登録する</Busy></button>
    {busy && step && <p role="status" className="text-sm text-sky-300">{step}</p>}{msg && <p role="alert" className="text-sm text-amber-300">{msg}</p>}</form>;
}

/** 名前・説明・使うチャンネル(ジャンル)の変更と、キャラクターの削除。 */
export function CharacterEdit({ c, genres }: { c: { id: string; name: string; description: string | null; genre_ids: string[]; voice?: { reading?: string } | null }; genres: { id: string; name: string }[] }) {
  const r = useRouter(); const [name, setName] = useState(c.name); const [yomi, setYomi] = useState<string>(c.voice?.reading ?? ""); const [desc, setDesc] = useState(c.description ?? ""); const [sel, setSel] = useState<string[]>(c.genre_ids ?? []); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState("");
  return <div className="card p-3 space-y-3"><div className="grid sm:grid-cols-2 gap-3"><Field label="名前"><input className="inp" value={name} onChange={(e) => setName(e.target.value)} maxLength={40} /></Field><Field label="名前の読み（ひらがな）" hint="読み上げで使います"><input className="inp" value={yomi} onChange={(e) => setYomi(e.target.value)} maxLength={60} placeholder="例: しおん" /></Field><Field label="説明（任意）"><input className="inp" value={desc} onChange={(e) => setDesc(e.target.value)} maxLength={500} /></Field></div>
    <div><span className="lbl">使うチャンネル（ジャンル）</span><GenrePicker genres={genres} sel={sel} setSel={setSel} /></div>
    <div className="flex flex-wrap items-center gap-2"><button disabled={busy || !name.trim()} className="btn btn-acc disabled:opacity-60" onClick={async () => { setBusy(true); const x = await api(`/api/characters/${c.id}`, "PATCH", { name: name.trim(), reading: yomi.trim(), description: desc, genre_ids: sel }); setBusy(false); setMsg(x.ok ? "保存しました" : x.data?.message ?? "保存できませんでした"); if (x.ok) r.refresh(); }}><Busy on={busy}>変更を保存</Busy></button>
      <ActionButton danger method="DELETE" url={`/api/characters/${c.id}`} to="/characters" label={<span className="inline-flex items-center gap-1.5"><Icon name="trash" />削除</span>} confirm="このキャラクターを完全に削除します（元に戻せません。Drive上の画像は残ります）。動画で使用済みの場合は削除できません。よろしいですか？" />{msg && <span role="status" className="text-sm text-emerald-300">{msg}</span>}</div></div>;
}

export const LABELS: [string, string][] = [["base", "基本イラスト（通常・口を閉じた状態）"],
  ["mouth_closed", "口：閉じた"], ["mouth_open", "口：大きく開いた"], ["mouth_small", "口：小さく開いた"], ["mouth_wide", "口：横に広げた（い）"], ["mouth_round", "口：丸い（お・う）"],
  ["eyes_closed", "目を閉じた（まばたき）"],
  ["expr_smile", "表情：笑い顔"], ["expr_cry", "表情：泣き顔"], ["expr_angry", "表情：怒り顔"], ["expr_depressed", "表情：落ち込み"], ["expr_panic", "表情：焦り"],
  ["expr_smug", "表情：ドヤ顔"], ["expr_mock", "表情：嘲り（馬鹿にした顔）"], ["expr_surprise", "表情：驚き"], ["expr_confused", "表情：困惑"], ["expr_serious", "表情：真剣"], ["expr_sad", "表情：悲しみ"],
  ["pose_explain", "ポーズ：解説"], ["pose_point", "ポーズ：指差し"], ["pose_think", "ポーズ：考える"], ["pose_joy", "ポーズ：喜ぶ"], ["pose_trouble", "ポーズ：困る"], ["pose_surprise", "ポーズ：驚く"]];
/** 1画面登録で一緒に選べる差分 */
export const QUICK_VARIANTS: [string, string, string][] = [["mouth_open", "口を開けた", "口を大きく開けた"], ["expr_smile", "笑い顔", "笑顔の"], ["expr_cry", "泣き顔", "涙を流して泣いている"], ["expr_angry", "怒り顔", "怒った"], ["expr_depressed", "落ち込み", "肩を落として落ち込んだ"], ["expr_panic", "焦り", "冷や汗をかいて焦った"], ["expr_smug", "ドヤ顔", "得意げなドヤ顔の"], ["expr_mock", "嘲り", "相手を馬鹿にしたような"], ["eyes_closed", "目を閉じた", "目を閉じた"]];

export const PROMPTS = {
  base: "オリジナルの2Dアニメ調キャラクターを1体作成してください。正面向き、腰から上、背景は透過（無理なら単色の白）、顔のパーツが髪や小物で隠れないこと、腕は体と大きく重ならない、装飾は少なめ。既存のキャラクターや実在の人物に似せないでください。",
  variant: "添付した基本キャラクターと同じデザイン（髪型・目の色・顔の形・衣装・装飾・体格・画角・位置・サイズ）を完全に維持したまま、【〇〇（例: 泣き顔／笑い顔／怒り顔／落ち込み／焦り／口を大きく開けた）】の状態だけを変えた画像を1枚作成してください。表情差分の場合は口を閉じたまま、背景は同じ、構図は変更しないでください。",
};

/** ファイル名から差分の種類を推定(例: mouth_open.png / 笑顔.png / smile.webp)。 */
const GUESS: [string, RegExp][] = [
  ["pose_explain", /pose_explain|解説/i], ["pose_point", /point|指差/i], ["pose_think", /think|考/i], ["pose_joy", /pose_joy|喜/i], ["pose_trouble", /trouble|困る|困っ/i], ["pose_surprise", /pose_surprise|驚く/i],["mouth_open", /mouth_open|口.*(開|あ)|_a\b/i], ["mouth_wide", /mouth_wide|口.*(横|い)|_i\b/i], ["mouth_round", /mouth_round|口.*(丸|お|う)|_o\b/i],
  ["mouth_small", /mouth_small|口.*小|_e\b/i], ["mouth_closed", /mouth_closed|口.*閉/i], ["eyes_closed", /eyes?_closed|目.*閉|まばたき|blink/i],
  ["expr_smile", /smile|笑/i], ["expr_surprise", /expr_surprise|surprise|驚/i], ["expr_sad", /sad|悲/i], ["expr_angry", /angry|怒/i], ["expr_panic", /panic|焦/i], ["expr_cry", /cry|泣/i],
  ["expr_depressed", /depress|落ち込/i], ["expr_smug", /smug|ドヤ|得意/i], ["expr_mock", /mock|嘲|あざけ|煽/i], ["expr_confused", /confus|困惑/i], ["expr_serious", /serious|真剣/i],
  ["base", /base|基本|original/i]];
export const guessLabel = (name: string) => GUESS.find(([, re]) => re.test(name))?.[0] ?? "";

/** 登録前の画像の置き場(編集画面と同じ操作): まとめてドロップ→ファイル名で種類を自動判定、分からない物は種類を選ぶ。各枠にも直接ドロップ・タップ可。 */
function LocalSlots({ files, setFiles }: { files: Record<string, File>; setFiles: (fn: (f: Record<string, File>) => Record<string, File>) => void }) {
  const [over, setOver] = useState(""); const [pending, setPending] = useState<{ f: File; label: string }[]>([]); const [msg, setMsg] = useState("");
  const put = (label: string, f: File) => setFiles((x) => ({ ...x, [label]: f }));
  function dropMany(list0: FileList | File[]) {
    const list = Array.from(list0).filter((f) => f.type.startsWith("image/")); const auto = list.map((f) => ({ f, label: guessLabel(f.name) }));
    const known = auto.filter((x) => x.label); const rest = auto.filter((x) => !x.label);
    if (known.length) setFiles((x) => { const n = { ...x }; for (const k of known) n[k.label] = k.f; return n; });
    if (rest.length && !files.base && !known.some((k) => k.label === "base")) { const first = rest.shift()!; put("base", first.f); }   // 種類が分からない1枚目は基本イラストに(あとで変更可)
    setPending((p) => [...p, ...rest]); setMsg(rest.length ? `${rest.length}枚は種類が分からなかったので、下で選んでください` : `${list.length}枚を置きました（「登録する」でアップロードします）`);
  }
  const slot = (v: string, l: string) => {
    const f = files[v];
    return <label key={v} onDragOver={(e) => { e.preventDefault(); setOver(v); }} onDragLeave={() => setOver("")} onDrop={(e) => { e.preventDefault(); setOver(""); const x = e.dataTransfer.files?.[0]; if (x) put(v, x); }}
      className={`relative card p-2 text-xs cursor-pointer flex flex-col gap-1 ${over === v ? "!border-[var(--acc)] bg-[#1c2740]" : ""} ${v === "base" ? "ring-1 ring-[var(--acc)]/50" : ""}`}>
      <input type="file" accept="image/png,image/webp,image/jpeg" className="hidden" onChange={(e) => { const x = e.target.files?.[0]; if (x) put(v, x); e.target.value = ""; }} />
      <div className="h-24 rounded grid place-items-center overflow-hidden bg-[repeating-conic-gradient(#222_0_25%,#2c2c2c_0_50%)_50%/16px_16px]">
        {f ? <img src={URL.createObjectURL(f)} alt={l} className="h-full w-full object-contain" /> : <span className="text-slate-500 text-center px-1">ドロップ<br />またはタップ</span>}</div>
      <span className="truncate font-medium">{l.replace(/^(口|表情|ポーズ)：/, "")}{v === "base" && <Icon name="star" className="w-3 h-3 ml-1 text-amber-300 align-[-1px]" />}</span>
      <span className={`text-[10px] ${f ? "text-emerald-300" : "text-slate-500"}`}>{f ? "選択済み" : v === "base" ? "必須" : "未選択"}</span>
      {f && <button type="button" aria-label="外す" className="absolute top-1 right-1 rounded-full bg-black/60 w-6 h-6 grid place-items-center" onClick={(e) => { e.preventDefault(); setFiles((x) => { const n = { ...x }; delete n[v]; return n; }); }}><Icon name="x" className="w-3.5 h-3.5" /></button>}
    </label>;
  };
  const groups: [string, string][] = [["base", "基本"], ["mouth_", "口（口パク）"], ["eyes_", "目"], ["expr_", "表情"], ["pose_", "ポーズ"]];
  return <div className="space-y-3">
    <div onDragOver={(e) => { e.preventDefault(); setOver("*"); }} onDragLeave={() => setOver("")} onDrop={(e) => { e.preventDefault(); setOver(""); dropMany(e.dataTransfer.files); }}
      className={`card p-4 text-center border-dashed border-2 ${over === "*" ? "!border-[var(--acc)] bg-[#1c2740]" : ""}`}>
      <p className="text-sm font-medium">ここに画像をまとめてドロップ（複数可）</p>
      <p className="text-xs text-slate-400 mt-1">ファイル名から種類を自動で判定します（例: <code>基本.png</code> <code>笑顔.png</code> <code>口_あ.png</code> <code>pose_point.png</code>）。下の各枠に直接ドロップ・タップしても置けます。</p>
      <label className="btn mt-2 cursor-pointer">ファイルを選ぶ<input type="file" multiple accept="image/png,image/webp,image/jpeg" className="hidden" onChange={(e) => { if (e.target.files) dropMany(e.target.files); e.target.value = ""; }} /></label>
      {msg && <p role="status" className="text-xs text-emerald-300 mt-2">{msg}</p>}</div>
    {pending.length > 0 && <div className="card p-3 space-y-2"><b className="text-sm">種類を選んでください</b>{pending.map((p, i) => <div key={i} className="flex flex-wrap items-center gap-2 text-sm min-w-0"><span className="truncate max-w-full basis-full sm:basis-auto sm:max-w-[45%]">{p.f.name}</span>
      <select className="inp min-w-0 flex-1" value={p.label} onChange={(e) => setPending((ps) => ps.map((q, j) => (j === i ? { ...q, label: e.target.value } : q)))}><option value="">選択…</option>{LABELS.map(([v, l]) => <option key={v} value={v}>{l}{files[v] ? "（差し替え）" : ""}</option>)}</select>
      <button type="button" className="btn" disabled={!p.label} onClick={() => { put(p.label, p.f); setPending((ps) => ps.filter((_, j) => j !== i)); }}>置く</button>
      <button type="button" className="btn" onClick={() => setPending((ps) => ps.filter((_, j) => j !== i))}>取消</button></div>)}</div>}
    {groups.map(([pre, title]) => <div key={pre}><h4 className="text-xs text-slate-400 mb-1">{title}</h4><div className="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-6 gap-2">{LABELS.filter(([v]) => (pre === "base" ? v === "base" : v.startsWith(pre))).map(([v, l]) => slot(v, l))}</div></div>)}
  </div>;
}

type Row = { id: string; label: string | null; name: string; drive_file_id: string; kind: string; source?: string };
export function OriginalsPanel({ characterId, rows }: { characterId: string; rows: Row[] }) {
  const r = useRouter(); const [copy, setCopy] = useState(""); const [busy, setBusy] = useState<Record<string, string>>({}); const [over, setOver] = useState(""); const [pending, setPending] = useState<{ f: File; label: string }[]>([]); const [msg, setMsg] = useState("");
  const byLabel = new Map<string, Row>(); for (const x of rows) if (x.label) byLabel.set(x.label, x);
  async function upload(f: File, label: string) {
    if (!label) return; setBusy((b) => ({ ...b, [label]: "アップロード中…" }));
    try {
      const u = await uploadToDrive(f, `06_Characters/${characterId}`);
      if (u.width && Math.min(u.width, u.height ?? 0) < 640) throw new Error("解像度が低すぎます(短辺640px以上)");
      const sb = supabaseBrowser(); const { data: c } = await sb.from("characters").select("code").eq("id", characterId).single();
      const old = byLabel.get(label); if (old) await api(`/api/characters/${characterId}/assets/${old.id}`, "DELETE");           // 同じ種類は差し替え(古いファイルはDriveからも削除)
      const { error } = await sb.from("character_assets").insert({ character_id: characterId, kind: label === "base" ? "original" : "variant", name: u.name, label, drive_file_id: u.id, sha256: u.sha256, width: u.width, height: u.height, source: "chatgpt", meta: { code: c?.code } });
      if (error) throw new Error("登録できませんでした");
      setBusy((b) => ({ ...b, [label]: "" })); r.refresh();
    } catch (e) { setBusy((b) => ({ ...b, [label]: (e as Error).message })); }
  }
  async function remove(x: Row) {
    if (!confirm(`「${LABELS.find((l) => l[0] === x.label)?.[1] ?? x.label}」の画像を外しますか？（次のモデル化から使われません）`)) return;
    await api(`/api/characters/${characterId}/assets/${x.id}`, "DELETE"); r.refresh();
  }
  function dropMany(files: FileList | File[]) {
    const list = Array.from(files).filter((f) => f.type.startsWith("image/")); const auto = list.map((f) => ({ f, label: guessLabel(f.name) }));
    auto.filter((x) => x.label).forEach((x) => upload(x.f, x.label)); const rest = auto.filter((x) => !x.label);
    setPending((p) => [...p, ...rest]); setMsg(rest.length ? `${rest.length}枚は種類が分からなかったので、下で選んでください` : `${auto.length}枚を登録しています`);
  }
  const slot = (v: string, l: string) => {
    const x = byLabel.get(v); const st = busy[v];
    return <label key={v} onDragOver={(e) => { e.preventDefault(); setOver(v); }} onDragLeave={() => setOver("")} onDrop={(e) => { e.preventDefault(); setOver(""); const f = e.dataTransfer.files?.[0]; if (f) upload(f, v); }}
      className={`relative card p-2 text-xs cursor-pointer flex flex-col gap-1 ${over === v ? "!border-[var(--acc)] bg-[#1c2740]" : ""} ${v === "base" ? "ring-1 ring-[var(--acc)]/50" : ""}`}>
      <input type="file" accept="image/png,image/webp,image/jpeg" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f, v); e.target.value = ""; }} />
      <div className="h-24 rounded grid place-items-center overflow-hidden bg-[repeating-conic-gradient(#222_0_25%,#2c2c2c_0_50%)_50%/16px_16px]">
        {x ? <img src={`/api/media/${x.drive_file_id}`} alt={l} className="h-full w-full object-contain" loading="lazy" /> : <span className="text-slate-500 text-center px-1">ドロップ<br />またはタップ</span>}</div>
      <span className="truncate font-medium">{l.replace(/^(口|表情|ポーズ)：/, "")}{v === "base" && <Icon name="star" className="w-3 h-3 ml-1 text-amber-300 align-[-1px]" />}</span>
      <span className={`text-[10px] ${st ? "text-amber-300" : x ? (x.source === "inpainted" ? "text-sky-300" : "text-emerald-300") : "text-slate-500"}`}>{st || (x ? (x.source === "inpainted" ? "AI生成" : "登録済み") : "未登録")}</span>
      {x && !st && <button type="button" aria-label="外す" className="absolute top-1 right-1 rounded-full bg-black/60 w-6 h-6 grid place-items-center" onClick={(e) => { e.preventDefault(); remove(x); }}><Icon name="x" className="w-3.5 h-3.5" /></button>}
    </label>;
  };
  const groups: [string, string][] = [["base", "基本"], ["mouth_", "口（口パク）"], ["eyes_", "目"], ["expr_", "表情"], ["pose_", "ポーズ"]];
  return <div className="space-y-3">
    <div onDragOver={(e) => { e.preventDefault(); setOver("*"); }} onDragLeave={() => setOver("")} onDrop={(e) => { e.preventDefault(); setOver(""); dropMany(e.dataTransfer.files); }}
      className={`card p-4 text-center border-dashed border-2 ${over === "*" ? "!border-[var(--acc)] bg-[#1c2740]" : ""}`}>
      <p className="text-sm font-medium">ここに画像をまとめてドロップ（複数可）</p>
      <p className="text-xs text-slate-400 mt-1">ファイル名から種類を自動で判定します（例: <code>笑顔.png</code> <code>口_あ.png</code> <code>mouth_open.png</code> <code>pose_point.png</code>）。下の各枠に直接ドロップ・タップしても登録できます。同じ種類は差し替えになります。</p>
      <label className="btn mt-2 cursor-pointer">ファイルを選ぶ<input type="file" multiple accept="image/png,image/webp,image/jpeg" className="hidden" onChange={(e) => { if (e.target.files) dropMany(e.target.files); e.target.value = ""; }} /></label>
      {msg && <p role="status" className="text-xs text-emerald-300 mt-2">{msg}</p>}</div>
    {pending.length > 0 && <div className="card p-3 space-y-2"><b className="text-sm">種類を選んでください</b>{pending.map((p, i) => <div key={i} className="flex flex-wrap items-center gap-2 text-sm min-w-0"><span className="truncate max-w-full basis-full sm:basis-auto sm:max-w-[45%]">{p.f.name}</span>
      <select className="inp min-w-0 flex-1" value={p.label} onChange={(e) => setPending((ps) => ps.map((q, j) => (j === i ? { ...q, label: e.target.value } : q)))}><option value="">選択…</option>{LABELS.map(([v, l]) => <option key={v} value={v}>{l}{byLabel.has(v) ? "（差し替え）" : ""}</option>)}</select>
      <button type="button" className="btn" disabled={!p.label} onClick={() => { upload(p.f, p.label); setPending((ps) => ps.filter((_, j) => j !== i)); }}>登録</button>
      <button type="button" className="btn" onClick={() => setPending((ps) => ps.filter((_, j) => j !== i))}>取消</button></div>)}</div>}
    {groups.map(([pre, title]) => <div key={pre}><h4 className="text-xs text-slate-400 mb-1">{title}</h4><div className="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-6 gap-2">{LABELS.filter(([v]) => (pre === "base" ? v === "base" : v.startsWith(pre))).map(([v, l]) => slot(v, l))}</div></div>)}
    <p className="text-xs text-slate-500">星印の基本イラストは必須。差分は基本イラストと同じ構図で作ってください（無い差分はモデル化の時にAIが自動生成、または自動合成）。右上の×で外した画像は次のモデル化から使われません。</p>
    <details className="card p-3 text-sm"><summary className="cursor-pointer">ChatGPTに依頼する文章の例（コピーして使えます）</summary>
      {(["base", "variant"] as const).map((k) => <div key={k} className="mt-2"><div className="text-xs text-slate-400">{k === "base" ? "基本イラスト" : "差分（口・表情・ポーズなど）"}</div><p className="text-xs bg-slate-900 rounded p-2 mt-1">{PROMPTS[k]}</p>
        <button className="btn mt-1 text-xs" onClick={async () => { await navigator.clipboard.writeText(PROMPTS[k]); setCopy(k); }}>{copy === k ? "コピーしました" : "コピー"}</button></div>)}</details></div>;
}

export function RightsPanel({ characterId, character, rights }: { characterId: string; character: Record<string, any>; rights: Record<string, any>[] }) {
  const r = useRouter(); const il = rights.find((x) => x.kind === "illustration") ?? {}; const [f, setF] = useState({ holder: il.holder ?? "", license: il.license ?? "", terms_url: il.terms_url ?? "", commercial_ok: il.commercial_ok ?? true, credit_text: il.credit_text ?? "", originality_checked: il.originality_checked ?? false });
  const [v, setV] = useState<Record<string, any>>(character.voice ?? {}); const [per, setPer] = useState(character.personality ?? ""); const [lay, setLay] = useState(character.layout_default ?? "left"); const [msg, setMsg] = useState("");
  return <form className="space-y-3" onSubmit={async (e) => { e.preventDefault(); const sb = supabaseBrowser();
    const { data: cur } = await sb.from("characters").select("voice").eq("id", characterId).maybeSingle();     // 名前の読みは「基本情報」側で管理(古い値で上書きしない)
    const a = await sb.from("characters").update({ voice: { ...v, reading: cur?.voice?.reading ?? v.reading }, personality: per, layout_default: lay }).eq("id", characterId);
    const b = il.id ? await sb.from("character_rights").update({ ...f, kind: "illustration" }).eq("id", il.id) : await sb.from("character_rights").insert({ ...f, kind: "illustration", character_id: characterId });
    setMsg(a.error || b.error ? "保存できませんでした" : "保存しました"); r.refresh(); }}>
    <div className="card p-3 grid sm:grid-cols-2 gap-3"><h3 className="font-bold sm:col-span-2">イラストの権利</h3><Field label="権利者"><input className="inp" value={f.holder} onChange={(e) => setF({ ...f, holder: e.target.value })} /></Field><Field label="ライセンス/利用条件"><input className="inp" value={f.license} onChange={(e) => setF({ ...f, license: e.target.value })} placeholder="例: 自作(ChatGPT生成・商用利用可の範囲で使用)" /></Field>
      <Field label="規約のURL"><input className="inp" value={f.terms_url} onChange={(e) => setF({ ...f, terms_url: e.target.value })} /></Field><Field label="クレジット表記(概要欄に自動挿入)"><input className="inp" value={f.credit_text} onChange={(e) => setF({ ...f, credit_text: e.target.value })} /></Field>
      <label className="flex items-center gap-2"><input type="checkbox" checked={f.commercial_ok} onChange={(e) => setF({ ...f, commercial_ok: e.target.checked })} /> 商用利用できる</label>
      <label className="flex items-center gap-2"><input type="checkbox" checked={f.originality_checked} onChange={(e) => setF({ ...f, originality_checked: e.target.checked })} /> 既存キャラクター・著名人に似ていないことを確認した</label></div>
    <div className="card p-3 grid grid-cols-2 gap-3"><h3 className="font-bold col-span-2">声とキャラ設定</h3><p className="col-span-2 -mt-2 text-xs text-slate-400">日本語の動画はVOICEVOXの声、外国語の動画はGemini TTSの声（下で選択）で話します。</p>
      <div className="col-span-2"><VoicePicker value={v.speaker ?? 3} onChange={(id, cr) => setV({ ...v, speaker: id, credit: cr })} /></div>
      <div className="col-span-2"><span className="lbl">外国語チャンネルでの声（Gemini TTS）</span><p className="text-xs text-slate-500 mb-1">英語などの外国語の動画に出る時の声です。日本語の動画では上のVOICEVOXの声を使います。</p><TtsVoicePicker voice={v.tts_voice} style={v.tts_style} onChange={(tv, ts) => setV({ ...v, tts_voice: tv, tts_style: ts })} /></div>
      <Field label="話速"><input className="inp" type="number" step="0.05" value={v.speed ?? 1.05} onChange={(e) => setV({ ...v, speed: +e.target.value })} /></Field><Field label="標準レイアウト"><select className="inp" value={lay} onChange={(e) => setLay(e.target.value)}>{[["left", "左"], ["right", "右"], ["bottom", "下部"], ["center", "中央"], ["small", "小さめ"]].map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      <div className="col-span-2"><Field label="口調・性格（台本に反映）"><textarea className="inp" rows={2} value={per} onChange={(e) => setPer(e.target.value)} /></Field></div></div>
    <button className="btn btn-acc">保存</button>{msg && <span role="status" className="ml-3 text-sm text-emerald-300">{msg}</span>}</form>;
}

export function BuildPanel({ characterId }: { characterId: string }) {
  const [fb, setFb] = useState(["", "", "", ""]); const [auto, setAuto] = useState(true); const [regen, setRegen] = useState(false);
  return <div className="card p-3 space-y-2"><p className="text-sm">AIがキャラ本人の顔・目・口の位置を見つけ（頭の上のお面や帽子は除外）、足りない差分（口の形・まばたき・笑顔/驚き/悲しみ/怒り/焦り/泣き/落ち込み/ドヤ顔/嘲り・ポーズ6種）を基本イラスト1枚から自動で作ります。</p>
    <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> 足りない差分をAIで自動生成する（有料キーが必要・1キャラ約$0.75、AI予算の「再生成・編集」枠から。生成済みの差分は次回から再利用）</label>
    {auto && <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={regen} onChange={(e) => setRegen(e.target.checked)} /> AIの差分を作り直す（設定で画像編集モデルを変えた時など。前回AIで作った差分を捨てて全部作り直します）</label>}
    <p className="text-sm text-slate-400">登録した画像から、背景透過・パーツ分離・口形/まぶた/表情/ポーズ・プレビューまで自動で作ります（新しい版として保存され、過去の版や動画には影響しません）。</p>
    <details className="text-sm"><summary className="cursor-pointer text-slate-300">顔の位置を手動で指定する（自動推定がずれる場合）</summary><div className="grid grid-cols-4 gap-2 mt-2">{["x1", "y1", "x2", "y2"].map((l, i) => <Field key={l} label={l}><input className="inp" inputMode="numeric" value={fb[i]} onChange={(e) => setFb(fb.map((x, j) => (j === i ? e.target.value : x)))} /></Field>)}</div><p className="text-xs text-slate-500 mt-1">基本イラストの顔の範囲(ピクセル)。空欄なら自動。</p></details>
    <ActionButton url={`/api/characters/${characterId}/build`} body={{ ...(fb.every((x) => x !== "" && !isNaN(+x)) ? { face_box: fb.map(Number) } : {}), auto_variants: auto, regen_variants: auto && regen }} label="モデルを作る（自動）" done="開始しました。完了まで数分かかります。" acc /></div>;
}
