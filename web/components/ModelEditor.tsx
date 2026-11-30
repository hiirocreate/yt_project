"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "./ui";

type Spec = { file?: string | null; box: [number, number, number, number]; source?: string; scale?: number; z?: number; id?: string };
type Model = { canvas: [number, number]; base: string; mouths: Record<string, Spec>; eyes_closed: Spec[]; expressions: Record<string, Spec>; parts: Spec[]; poses: Record<string, { file: string }>; anchors: Record<string, number[]>; [k: string]: unknown };
const MOUTH_JP: Record<string, string> = { closed: "閉じ口", small: "小さく開く", open: "大きく開く", wide: "横に広げる", round: "丸い" };

/** 簡易モデル編集: パーツ位置/サイズ/重なり順、口形・表情の割り当て、表示確認(口形・表情・瞬き)。保存すると新しい版として追加され、過去の版は変わらない。 */
export function ModelEditor({ characterId, versionId, model: init, files }: { characterId: string; versionId: string; model: Model; files: Record<string, string> }) {
  const [m, setM] = useState<Model>(JSON.parse(JSON.stringify(init))); const [sel, setSel] = useState("mouth:open"); const [shape, setShape] = useState("closed"); const [expr, setExpr] = useState(""); const [blink, setBlink] = useState(false); const [msg, setMsg] = useState("");
  const cv = useRef<HTMLCanvasElement>(null); const imgs = useRef<Record<string, HTMLImageElement>>({}); const [tick, setTick] = useState(0);
  const items = useMemo(() => [...Object.keys(m.mouths).filter((k) => m.mouths[k].file).map((k) => `mouth:${k}`), ...m.eyes_closed.map((_, i) => `eye:${i}`), ...Object.keys(m.expressions).map((k) => `expr:${k}`), ...m.parts.map((p) => `part:${p.id}`)], [m]);
  const get = (key: string): Spec | undefined => { const [t, k] = key.split(":"); return t === "mouth" ? m.mouths[k] : t === "eye" ? m.eyes_closed[+k] : t === "expr" ? m.expressions[k] : m.parts.find((p) => p.id === k); };
  const load = (name: string) => { if (!files[name]) return null; if (!imgs.current[name]) { const i = new Image(); i.onload = () => setTick((x) => x + 1); i.src = `/api/media/${files[name]}`; imgs.current[name] = i; } return imgs.current[name].complete ? imgs.current[name] : null; };
  useEffect(() => {
    const c = cv.current; if (!c) return; const [W, H] = m.canvas; const k = 320 / W; c.width = 320; c.height = Math.round(H * k); const g = c.getContext("2d")!; g.clearRect(0, 0, c.width, c.height);
    const draw = (s: Spec | undefined) => { if (!s?.file) return; const im = load(s.file); if (im) g.drawImage(im, s.box[0] * k, s.box[1] * k, im.naturalWidth * (s.scale ?? 1) * k, im.naturalHeight * (s.scale ?? 1) * k); };
    const b = load(m.base); if (b) g.drawImage(b, 0, 0, c.width, c.height);
    if (expr) draw(m.expressions[expr]); if (blink) m.eyes_closed.forEach(draw); if (shape !== "closed") draw(m.mouths[shape]); [...m.parts].sort((a, b2) => (a.z ?? 10) - (b2.z ?? 10)).forEach(draw);
    const s = get(sel); if (s) { g.strokeStyle = "#ffcc33"; g.lineWidth = 2; const im = s.file ? imgs.current[s.file] : null; const w = im ? im.naturalWidth * (s.scale ?? 1) : s.box[2] - s.box[0], h = im ? im.naturalHeight * (s.scale ?? 1) : s.box[3] - s.box[1]; g.strokeRect(s.box[0] * k, s.box[1] * k, w * k, h * k); }
  }, [m, sel, shape, expr, blink, tick]); // eslint-disable-line react-hooks/exhaustive-deps
  const cur = get(sel); const upd = (p: Partial<Spec>) => setM((x) => { const y: Model = JSON.parse(JSON.stringify(x)); const [t, k] = sel.split(":"); const tgt = t === "mouth" ? y.mouths[k] : t === "eye" ? y.eyes_closed[+k] : t === "expr" ? y.expressions[k] : y.parts.find((q) => q.id === k)!; Object.assign(tgt, p); return y; });
  const nudge = (dx: number, dy: number) => cur && upd({ box: [cur.box[0] + dx, cur.box[1] + dy, cur.box[2] + dx, cur.box[3] + dy] });
  const mouthFiles = Object.keys(files).filter((n) => n.startsWith("mouth_")); const exprFiles = Object.keys(files).filter((n) => n.startsWith("expr_"));
  return <div className="grid md:grid-cols-[340px_1fr] gap-4">
    <div className="space-y-2"><canvas ref={cv} className="w-full rounded-xl bg-[repeating-conic-gradient(#222_0_25%,#2c2c2c_0_50%)_50%/16px_16px]" aria-label="モデルのプレビュー" />
      <div className="flex flex-wrap gap-1.5">{Object.keys(MOUTH_JP).map((s) => <button key={s} type="button" onClick={() => setShape(s)} aria-pressed={shape === s} className={`btn text-xs ${shape === s ? "btn-acc" : ""}`}>{MOUTH_JP[s]}</button>)}</div>
      <div className="flex flex-wrap gap-1.5"><button type="button" className={`btn text-xs ${expr === "" ? "btn-acc" : ""}`} onClick={() => setExpr("")}>通常</button>{Object.keys(m.expressions).map((e) => <button key={e} type="button" className={`btn text-xs ${expr === e ? "btn-acc" : ""}`} onClick={() => setExpr(e)}>{e}</button>)}<button type="button" className={`btn text-xs ${blink ? "btn-acc" : ""}`} onClick={() => setBlink(!blink)}>目を閉じる</button></div></div>
    <div className="space-y-3"><label className="block"><span className="lbl">編集するパーツ</span><select className="inp" value={sel} onChange={(e) => setSel(e.target.value)}>{items.map((i) => <option key={i} value={i}>{i}</option>)}</select></label>
      {cur && <div className="card p-3 space-y-3"><div className="text-xs text-slate-400">位置 x={Math.round(cur.box[0])}, y={Math.round(cur.box[1])}（元画像の座標）／出所: {cur.source ?? "-"}</div>
        <div className="grid grid-cols-4 gap-1.5 max-w-xs">{[["↖", -5, -5], ["↑", 0, -5], ["↗", 5, -5], ["←", -5, 0], ["·", 0, 0], ["→", 5, 0], ["↙", -5, 5], ["↓", 0, 5], ["↘", 5, 5]].map(([l, dx, dy], i) => <button key={i} type="button" className="btn px-0" onClick={() => nudge(+dx, +dy)} aria-label={`位置 ${l}`}>{l}</button>)}<button type="button" className="btn text-xs" onClick={() => nudge(0, -1)}>1px↑</button><button type="button" className="btn text-xs" onClick={() => nudge(0, 1)}>1px↓</button></div>
        <label className="block"><span className="lbl">サイズ {(cur.scale ?? 1).toFixed(2)}倍</span><input type="range" min={0.6} max={1.6} step={0.01} value={cur.scale ?? 1} onChange={(e) => upd({ scale: +e.target.value })} className="w-full" /></label>
        {sel.startsWith("part:") && <label className="block"><span className="lbl">重なり順（大きいほど手前）: {cur.z ?? 10}</span><input type="range" min={1} max={99} value={cur.z ?? 10} onChange={(e) => upd({ z: +e.target.value })} className="w-full" /></label>}
        {sel.startsWith("mouth:") && <label className="block"><span className="lbl">この口形に使う画像</span><select className="inp" value={cur.file ?? ""} onChange={(e) => upd({ file: e.target.value })}>{mouthFiles.map((f) => <option key={f}>{f}</option>)}</select></label>}
        {sel.startsWith("expr:") && <label className="block"><span className="lbl">この表情に使う画像</span><select className="inp" value={cur.file ?? ""} onChange={(e) => upd({ file: e.target.value })}>{exprFiles.map((f) => <option key={f}>{f}</option>)}</select></label>}</div>}
      <button type="button" className="btn btn-acc" onClick={async () => { const r = await api(`/api/characters/${characterId}/versions/${versionId}/edit`, "POST", { model: m }); setMsg(r.ok ? `新しい版(v${r.data.version})として保存しました。プレビューの生成後に確認・承認してください。` : r.data?.message ?? "保存できませんでした"); }}>新しい版として保存</button>
      {msg && <p role="status" className="text-sm text-emerald-300">{msg}</p>}</div></div>;
}
