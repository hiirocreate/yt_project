"use client";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

export type VideoRow = { id: string; title: string; genre: string; published: string; keywords: string[]; structure: string; views: number; likes: number; comments: number;
  retention: number | null; subs: number; series: { day: string; views: number }[]; bgm?: string; bgmMood?: string;
  keep?: { curve: [number, number][]; scenes: { idx: number; start: number; end: number; keep_start: number; keep_end: number; drop_per_sec: number; text: string; kind: string }[]; hook?: number | null } };
const MOOD: Record<string, string> = { calm: "落ち着き", upbeat: "明るい", tense: "緊張感", cinematic: "壮大" };

/* 色: カテゴリは固定順(検証済み・暗い背景用)。文字は系列色を使わず文字色で。 */
const SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23"]; const OTHER = "#5b6680";
const INK = "#e8ecf6", INK2 = "#93a0c0", GRID = "#1f2a44", SURF = "#121a2b";
const STRUCT: Record<string, string> = { question: "問いかけ", shock: "衝撃の事実", story: "エピソード", myth: "誤解を覆す", list: "ポイント列挙", compare: "比較", "": "まとめ風/不明" };
const RANGES = [["7", "7日"], ["28", "28日"], ["90", "90日"], ["all", "全期間"]] as const;
const n = (v: number) => v >= 10000 ? `${(v / 10000).toFixed(v >= 100000 ? 0 : 1)}万` : v.toLocaleString();
const md = (d: string) => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;

/** 期間内の日ごとの増加分(スナップショットの差) */
function daily(series: { day: string; views: number }[], from: string) {
  const out: Record<string, number> = {}; let prev = 0;
  for (const p of series) { const d = Math.max(p.views - prev, 0); prev = p.views; if (p.day >= from) out[p.day] = (out[p.day] ?? 0) + d; }
  return out;
}

export function Analytics({ videos, genres, now }: { videos: VideoRow[]; genres: Record<string, string>; now: number }) {
  const [range, setRange] = useState<string>("28"); const [genre, setGenre] = useState(""); const [pie, setPie] = useState<"genre" | "structure">("genre");
  const [kwSort, setKwSort] = useState<"avg" | "count" | "ret">("avg"); const [dim, setDim] = useState<"kw" | "mood" | "bgm">("kw"); const [sel, setSel] = useState<string | null>(null); const [listSort, setListSort] = useState<"views" | "ret" | "new">("views");
  const from = useMemo(() => range === "all" ? "0000" : new Date(now - (+range) * 864e5).toISOString().slice(0, 10), [range, now]);
  const vs = useMemo(() => videos.filter((v) => !genre || v.genre === genre), [videos, genre]);
  const per = useMemo(() => vs.map((v) => { const d = daily(v.series, from); return { ...v, gained: Object.values(d).reduce((a, b) => a + b, 0), d }; }), [vs, from]);

  const days = useMemo(() => { const m: Record<string, number> = {}; for (const v of per) for (const [k, x] of Object.entries(v.d)) m[k] = (m[k] ?? 0) + x; return Object.entries(m).sort(([a], [b]) => a.localeCompare(b)); }, [per]);
  const total = per.reduce((a, v) => a + v.gained, 0); const likes = vs.reduce((a, v) => a + v.likes, 0); const allViews = vs.reduce((a, v) => a + v.views, 0);
  const rets = vs.filter((v) => v.retention != null); const ret = rets.length ? rets.reduce((a, v) => a + (v.retention ?? 0), 0) / rets.length : null;
  const subs = vs.reduce((a, v) => a + v.subs, 0);

  const share = useMemo(() => { const m: Record<string, number> = {}; for (const v of per) { const k = pie === "genre" ? (genres[v.genre] ?? "未分類") : (STRUCT[v.structure] ?? v.structure); m[k] = (m[k] ?? 0) + v.gained; }
    const e = Object.entries(m).filter(([, x]) => x > 0).sort((a, b) => b[1] - a[1]); const top = e.slice(0, 5); const rest = e.slice(5).reduce((a, [, x]) => a + x, 0);
    return rest > 0 ? [...top, ["その他", rest] as [string, number]] : top; }, [per, pie, genres]);

  const kws = useMemo(() => { const m: Record<string, { v: number; c: number; r: number[] }> = {};
    const keys = (v: (typeof per)[number]) => dim === "kw" ? v.keywords : dim === "mood" ? (v.bgmMood ? [MOOD[v.bgmMood] ?? v.bgmMood] : []) : (v.bgm ? [v.bgm] : []);
    for (const v of per) for (const k of keys(v)) { const x = (m[k] ??= { v: 0, c: 0, r: [] }); x.v += v.views; x.c += 1; if (v.retention != null) x.r.push(v.retention); }
    const rows = Object.entries(m).map(([k, x]) => ({ k, count: x.c, avg: x.v / x.c, ret: x.r.length ? x.r.reduce((a, b) => a + b, 0) / x.r.length : 0 }));
    return rows.sort((a, b) => kwSort === "count" ? b.count - a.count : kwSort === "ret" ? b.ret - a.ret : b.avg - a.avg).slice(0, 10); }, [per, kwSort, dim]);

  const hours = useMemo(() => { const m = Array.from({ length: 24 }, () => [] as number[]);
    for (const v of vs) { const h = (new Date(v.published).getUTCHours() + 9) % 24; const age = Math.max((now - +new Date(v.published)) / 864e5, 1); m[h].push(v.views / age); }
    return m.map((a, h) => ({ h, v: a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0, c: a.length })); }, [vs, now]);

  const list = useMemo(() => [...per].sort((a, b) => listSort === "new" ? b.published.localeCompare(a.published) : listSort === "ret" ? (b.retention ?? -1) - (a.retention ?? -1) : b.views - a.views), [per, listSort]);
  const detailRef = useRef<HTMLDivElement>(null); const maxV = Math.max(...list.map((v) => v.views), 1); const cur = per.find((v) => v.id === sel) ?? null;

  if (!videos.length) return <p className="card p-4 text-sm text-slate-400">まだデータがありません。YouTubeに投稿した翌日以降、毎日1回の更新で表示されます（設定 → 伸ばす機能・YouTubeの再連携が必要）。</p>;
  return <div className="space-y-4">
    <div className="flex flex-wrap items-center gap-2" role="toolbar" aria-label="絞り込み">
      {RANGES.map(([k, l]) => <button key={k} className="chip" aria-current={range === k} onClick={() => setRange(k)}>{l}</button>)}
      <select className="chip !pr-2" value={genre} onChange={(e) => setGenre(e.target.value)} aria-label="ジャンル"><option value="">すべてのジャンル</option>{Object.entries(genres).map(([id, nm]) => <option key={id} value={id}>{nm}</option>)}</select>
    </div>

    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <Kpi label="期間の再生数" value={n(total)} sub={`累計 ${n(allViews)}`} spark={days.map(([, x]) => x)} />
      <Kpi label="平均視聴率" value={ret != null ? `${ret.toFixed(1)}%` : "—"} sub={ret != null ? (ret >= 70 ? "良好" : ret >= 50 ? "ふつう" : "冒頭の引きを強化") : "データ待ち"} />
      <Kpi label="高評価率" value={allViews ? `${((likes / allViews) * 100).toFixed(1)}%` : "—"} sub={`高評価 ${n(likes)}`} />
      <Kpi label="登録者の増加" value={`+${n(subs)}`} sub={`${vs.length}本の動画`} />
    </div>

    <Card title="再生数の推移" note="1日ごとの増加分（全動画の合計）"><LineChart pts={days} /></Card>

    <div className="grid lg:grid-cols-2 gap-4">
      <Card title="再生の内訳" right={<Seg v={pie} set={setPie} opts={[["genre", "ジャンル"], ["structure", "構成"]]} />}><Donut data={share} /></Card>
      <Card title="投稿時刻ごとの伸び" note="公開からの1日あたり再生（平均）"><HourBars data={hours} /></Card>
    </div>

    <Card title="要素別の伸び" right={<div className="flex flex-wrap gap-1.5 justify-end"><Seg v={dim} set={setDim} opts={[["kw", "キーワード"], ["mood", "BGMの雰囲気"], ["bgm", "BGM曲"]]} /><Seg v={kwSort} set={setKwSort} opts={[["avg", "平均再生"], ["ret", "視聴率"], ["count", "本数"]]} /></div>}>
      <div className="space-y-1.5">{kws.length === 0 && <p className="text-sm text-slate-400">{dim === "kw" ? "キーワードがありません。" : "BGMの記録がある動画がまだありません（今後作る動画から記録します）。"}</p>}
        {kws.map((k) => { const val = kwSort === "count" ? k.count : kwSort === "ret" ? k.ret : k.avg; const mx = Math.max(...kws.map((x) => kwSort === "count" ? x.count : kwSort === "ret" ? x.ret : x.avg), 1);
          return <div key={k.k} className="grid grid-cols-[7rem_1fr_auto] items-center gap-2 text-sm" title={`${k.k}: 平均${n(Math.round(k.avg))}回・視聴率${k.ret.toFixed(0)}%・${k.count}本`}>
            <span className="truncate">{k.k}</span><span className="h-2.5 rounded-r-[4px] bg-[#1a2440]"><span className="block h-full rounded-r-[4px]" style={{ width: `${(val / mx) * 100}%`, background: SERIES[0] }} /></span>
            <span className="tabular-nums text-xs text-slate-300 w-24 text-right">{kwSort === "count" ? `${k.count}本` : kwSort === "ret" ? `${k.ret.toFixed(0)}%` : `${n(Math.round(k.avg))}回`}</span></div>; })}</div></Card>

    <Card title="動画" right={<Seg v={listSort} set={setListSort} opts={[["views", "再生順"], ["ret", "視聴率順"], ["new", "新しい順"]]} />}>
      <div className="lg:grid lg:grid-cols-[1fr_22rem] gap-4">
        <ul className="divide-y divide-white/5 max-h-[28rem] overflow-y-auto -mx-1" aria-label="動画一覧">
          {list.map((v) => <li key={v.id}><button className={`w-full text-left px-1 py-2 grid grid-cols-[1fr_auto] gap-x-3 items-center rounded-lg ${sel === v.id ? "bg-white/5" : "hover:bg-white/5"}`} aria-pressed={sel === v.id} onClick={() => { const on = sel !== v.id; setSel(on ? v.id : null); if (on && window.innerWidth < 1024) setTimeout(() => detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50); }}>
            <span className="truncate text-sm">{v.title}</span><span className="text-xs tabular-nums text-slate-300">{n(v.views)}回{v.retention != null ? ` · ${Math.round(v.retention)}%` : ""}</span>
            <span className="col-span-2 mt-1 h-1.5 rounded-r-[4px] bg-[#1a2440]"><span className="block h-full rounded-r-[4px]" style={{ width: `${(v.views / maxV) * 100}%`, background: sel === v.id ? SERIES[1] : SERIES[0] }} /></span></button></li>)}</ul>
        <div ref={detailRef} className="mt-3 lg:mt-0 scroll-mt-4">{cur ? <Detail v={cur} genre={genres[cur.genre]} /> : <p className="card p-4 text-sm text-slate-400 h-full grid place-items-center text-center">一覧から動画を選ぶと、<br />推移と内訳がここに出ます</p>}</div>
      </div></Card>
  </div>;
}

function Card({ title, note, right, children }: { title: string; note?: string; right?: ReactNode; children: ReactNode }) {
  return <section className="card p-4 min-w-0"><div className="flex flex-wrap items-start justify-between gap-2 mb-3"><div className="min-w-0"><h2 className="font-bold text-[15px]">{title}</h2>{note && <p className="text-xs text-slate-400">{note}</p>}</div>{right}</div>{children}</section>;
}
function Seg<T extends string>({ v, set, opts }: { v: T; set: (x: T) => void; opts: [T, string][] }) {
  return <div className="flex max-w-full overflow-x-auto rounded-full bg-[#0d1424] border border-[#1f2a44] p-0.5 text-xs">{opts.map(([k, l]) => <button key={k} className={`shrink-0 whitespace-nowrap px-2.5 py-1 rounded-full ${v === k ? "bg-[#2a3658] text-white" : "text-slate-400"}`} aria-pressed={v === k} onClick={() => set(k)}>{l}</button>)}</div>;
}
function Kpi({ label, value, sub, spark }: { label: string; value: string; sub?: string; spark?: number[] }) {
  return <div className="card p-3.5 min-w-0"><p className="text-xs text-slate-400">{label}</p><p className="text-2xl font-bold tabular-nums mt-0.5">{value}</p>
    <div className="flex items-end justify-between gap-2"><p className="text-xs text-slate-400">{sub}</p>{spark && spark.length > 1 && <Spark v={spark} />}</div></div>;
}
function Spark({ v }: { v: number[] }) {
  const w = 72, h = 22, mx = Math.max(...v, 1); const d = v.map((x, i) => `${i ? "L" : "M"}${(i / (v.length - 1)) * w},${h - 2 - (x / mx) * (h - 4)}`).join("");
  return <svg width={w} height={h} aria-hidden><path d={d} fill="none" stroke={SERIES[0]} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" /></svg>;
}

/** 折れ線(1系列)+十字線ツールチップ */
/** 視聴維持: 線=その時点で見ている割合、背景の帯=台本のシーン(緑=見続けられた・赤=離脱が多い)。シーンを押すと内容が出る。 */
function KeepChart({ k }: { k: NonNullable<VideoRow["keep"]> }) {
  const [ref, w] = useWidth<HTMLDivElement>(); const [pick, setPick] = useState<number | null>(null); const H = 120; const W = Math.max(w, 1);
  const end = Math.max(...k.scenes.map((s) => s.end), 1); const top = Math.max(...k.curve.map((c) => c[1]), 1);
  const x = (r: number) => r * W; const y = (v: number) => H - 4 - (v / top) * (H - 12);
  const drops = k.scenes.map((s) => s.drop_per_sec); const lo = Math.min(...drops), hi = Math.max(...drops);
  const col = (d: number) => { const t = hi > lo ? (d - lo) / (hi - lo) : 0.5; return t < 0.34 ? "rgba(0,168,136,.28)" : t > 0.66 ? "rgba(226,77,90,.30)" : "rgba(147,160,192,.12)"; };
  const ps = k.scenes.find((s) => s.idx === pick);
  return <div><div className="flex justify-between text-xs mb-1"><span className="text-slate-400">視聴維持（どの場面で見続けられたか）</span>{k.hook != null && <span className="tabular-nums">3秒後 {Math.round(k.hook * 100)}%</span>}</div>
    <div ref={ref} className="relative w-full" style={{ height: H }}>{w > 0 && <svg width={W} height={H} className="block" role="img" aria-label="視聴維持率のグラフ">
      {k.scenes.map((s) => <rect key={s.idx} x={x(s.start / end)} y={0} width={Math.max(x((s.end - s.start) / end) - 1, 1)} height={H} fill={col(s.drop_per_sec)} stroke={pick === s.idx ? "#e8ecf6" : "none"} onClick={() => setPick(pick === s.idx ? null : s.idx)} style={{ cursor: "pointer" }} />)}
      <polyline fill="none" stroke="#338ced" strokeWidth={2} points={k.curve.map(([r, v]) => `${x(r)},${y(v)}`).join(" ")} /></svg>}</div>
    <p className="text-[11px] text-slate-400 mt-1">{ps ? <>{Math.round(ps.start)}〜{Math.round(ps.end)}秒（{ps.kind}）: {Math.round(ps.keep_start * 100)}%→{Math.round(ps.keep_end * 100)}%「{ps.text}」</> : "緑=見続けられた場面 / 赤=離脱が多い場面。帯を押すと内容が出ます。結果は次の台本づくりに自動で反映します。"}</p></div>;
}
function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null); const [w, setW] = useState(0);
  useEffect(() => { const el = ref.current; if (!el) return; const ro = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width))); ro.observe(el); return () => ro.disconnect(); }, []);
  return [ref, w];
}
function niceTop(mx: number) { const p = Math.pow(10, Math.floor(Math.log10(Math.max(mx, 1)))); return ([1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((k) => k * p).find((t) => t >= mx) ?? 10 * p); }

function LineChart({ pts, height = 180 }: { pts: [string, number][]; height?: number }) {
  const [hi, setHi] = useState<number | null>(null); const [ref, cw] = useWidth<HTMLDivElement>(); const W = Math.max(cw, 240), H = height, L = 40, R = 8, T = 10, B = 22;
  if (pts.length < 2) return <p className="text-sm text-slate-400">2日分以上たまると表示されます。</p>;
  const mx = Math.max(...pts.map(([, v]) => v), 1); const top = niceTop(mx);
  const x = (i: number) => L + (i / (pts.length - 1)) * (W - L - R); const y = (v: number) => T + (1 - v / top) * (H - T - B);
  const path = pts.map(([, v], i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join(""); const area = `${path}L${x(pts.length - 1)},${y(0)}L${x(0)},${y(0)}Z`;
  const ticks = [0, top / 2, top]; const every = Math.ceil(pts.length / Math.max(Math.floor(W / 90), 2));
  return <div ref={ref} className="relative">{cw > 0 && <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className="block" role="img" aria-label="再生数の推移"
    onPointerMove={(e) => { const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect(); const px = ((e.clientX - r.left) / r.width) * W; setHi(Math.min(Math.max(Math.round(((px - L) / (W - L - R)) * (pts.length - 1)), 0), pts.length - 1)); }} onPointerLeave={() => setHi(null)}>
    {ticks.map((t) => <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke={GRID} strokeWidth={1} /><text x={L - 6} y={y(t) + 4} fill={INK2} fontSize={11} textAnchor="end">{n(t)}</text></g>)}
    {pts.map(([d], i) => i % every === 0 && <text key={d} x={x(i)} y={H - 6} fill={INK2} fontSize={11} textAnchor={i === 0 ? "start" : i >= pts.length - 1 ? "end" : "middle"}>{md(d)}</text>)}
    <path d={area} fill={SERIES[0]} opacity={0.12} /><path d={path} fill="none" stroke={SERIES[0]} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
    {hi != null && <g><line x1={x(hi)} x2={x(hi)} y1={T} y2={H - B} stroke={INK2} strokeWidth={1} strokeDasharray="3 3" /><circle cx={x(hi)} cy={y(pts[hi][1])} r={5} fill={SERIES[0]} stroke={SURF} strokeWidth={2} /></g>}
  </svg>}{hi != null && cw > 0 && <Tip left={`${(x(hi) / W) * 100}%`}>{md(pts[hi][0])}<b className="ml-2 tabular-nums">{pts[hi][1].toLocaleString()}回</b></Tip>}</div>;
}
function Tip({ left, children }: { left: string; children: ReactNode }) {
  return <div className="pointer-events-none absolute top-0 -translate-x-1/2 rounded-lg bg-[#0d1424] border border-[#2a3658] px-2.5 py-1 text-xs whitespace-nowrap shadow-lg" style={{ left }}>{children}</div>;
}

/** ドーナツ(最大6区分・7つ目以降は「その他」) + 凡例(値つき) */
function Donut({ data }: { data: [string, number][] }) {
  const [hi, setHi] = useState<number | null>(null); const sum = data.reduce((a, [, v]) => a + v, 0);
  if (!sum) return <p className="text-sm text-slate-400">この期間の再生はまだありません。</p>;
  const R = 70, r = 46, C = 80; let a0 = -Math.PI / 2; const gap = data.length > 1 ? 0.025 : 0;
  const arcs = data.map(([k, v], i) => { const a1 = a0 + (v / sum) * Math.PI * 2; const s = a0 + gap / 2, e = Math.max(a1 - gap / 2, s + 0.001); a0 = a1; const big = e - s > Math.PI ? 1 : 0;
    const p = (rad: number, ang: number) => `${C + rad * Math.cos(ang)},${C + rad * Math.sin(ang)}`;
    return { k, v, color: k === "その他" ? OTHER : SERIES[i % SERIES.length], d: `M${p(R, s)}A${R},${R} 0 ${big} 1 ${p(R, e)}L${p(r, e)}A${r},${r} 0 ${big} 0 ${p(r, s)}Z` }; });
  const show = hi != null ? arcs[hi] : null;
  return <div className="flex items-center gap-5"><svg viewBox="0 0 160 160" className="w-36 h-36 shrink-0" role="img" aria-label="再生の内訳">
    {arcs.length === 1 ? <circle cx={C} cy={C} r={(R + r) / 2} fill="none" stroke={arcs[0].color} strokeWidth={R - r} onPointerEnter={() => setHi(0)} onPointerLeave={() => setHi(null)} />   /* 1項目だけの時は円弧が描けないので輪を描く */
      : arcs.map((a, i) => <path key={a.k} d={a.d} fill={a.color} opacity={hi == null || hi === i ? 1 : 0.35} onPointerEnter={() => setHi(i)} onPointerLeave={() => setHi(null)} />)}
    <text x={C} y={C - 4} textAnchor="middle" fill={INK2} fontSize={10}>{show ? show.k.slice(0, 7) : "合計"}</text>
    <text x={C} y={C + 14} textAnchor="middle" fill={INK} fontSize={16} fontWeight={700}>{show ? `${Math.round((show.v / sum) * 100)}%` : n(sum)}</text></svg>
    <ul className="space-y-1.5 text-sm min-w-0 flex-1">{arcs.map((a, i) => <li key={a.k} className="flex items-center gap-2" onPointerEnter={() => setHi(i)} onPointerLeave={() => setHi(null)}>
      <span className="h-2.5 w-2.5 rounded-sm shrink-0" style={{ background: a.color }} /><span className="truncate flex-1">{a.k}</span><span className="tabular-nums text-xs text-slate-300">{Math.round((a.v / sum) * 100)}%</span></li>)}</ul></div>;
}

/** 0〜23時の縦棒(投稿があった時刻だけ濃く) */
function HourBars({ data }: { data: { h: number; v: number; c: number }[] }) {
  const [hi, setHi] = useState<number | null>(null); const mx = Math.max(...data.map((d) => d.v), 1); const W = 480, H = 150, B = 20, bw = W / 24;
  const best = data.reduce((a, d) => (d.v > a.v ? d : a), data[0]);
  return <div className="relative"><svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label="投稿時刻ごとの伸び">
    <line x1={0} x2={W} y1={H - B} y2={H - B} stroke={GRID} />
    {data.map((d) => { const h = d.c ? Math.max((d.v / mx) * (H - B - 14), 3) : 0;
      return <g key={d.h} onPointerEnter={() => setHi(d.h)} onPointerLeave={() => setHi(null)}><rect x={d.h * bw} y={0} width={bw} height={H} fill="transparent" />
        {d.c > 0 && <path d={`M${d.h * bw + 2},${H - B}V${H - B - h + 4}q0,-4 4,-4h${bw - 12}q4,0 4,4V${H - B}Z`} fill={d.h === best.h ? SERIES[1] : SERIES[0]} opacity={hi == null || hi === d.h ? 1 : 0.45} />}
        {d.h % 3 === 0 && <text x={d.h * bw + bw / 2} y={H - 5} fill={INK2} fontSize={11} textAnchor="middle">{d.h}</text>}</g>; })}
  </svg>{hi != null && <Tip left={`${((hi + 0.5) / 24) * 100}%`}>{hi}時台<b className="ml-2 tabular-nums">{data[hi].c ? `${n(Math.round(data[hi].v))}回/日・${data[hi].c}本` : "投稿なし"}</b></Tip>}
    {best.c > 0 && <p className="text-xs text-slate-400 mt-1">いちばん伸びやすいのは <b className="text-slate-200">{best.h}時台</b>（ジャンルの投稿時刻の参考に）</p>}</div>;
}

/** 選んだ動画の詳細: 累計再生の推移 + 指標 */
function Detail({ v, genre }: { v: VideoRow & { gained: number }; genre?: string }) {
  const like = v.views ? (v.likes / v.views) * 100 : 0;
  return <div className="card p-3.5 space-y-3 !bg-[#0f1626]"><div><a href={`https://www.youtube.com/shorts/${v.id}`} target="_blank" rel="noreferrer" className="font-bold text-sm hover:underline line-clamp-2">{v.title}</a>
    <p className="text-xs text-slate-400 mt-0.5">{genre ?? ""}{v.structure ? ` ・ ${STRUCT[v.structure] ?? v.structure}` : ""} ・ {new Date(v.published).toLocaleDateString("ja-JP", { timeZone: "Asia/Tokyo" })}公開</p></div>
    <LineChart pts={v.series.map((p) => [p.day, p.views] as [string, number])} height={130} />
    <div className="grid grid-cols-3 gap-2 text-center">{[["再生", n(v.views)], ["高評価", `${like.toFixed(1)}%`], ["コメント", n(v.comments)]].map(([l, x]) => <div key={l} className="rounded-lg bg-[#121a2b] py-2"><p className="text-[11px] text-slate-400">{l}</p><p className="font-bold tabular-nums">{x}</p></div>)}</div>
    <div><div className="flex justify-between text-xs mb-1"><span className="text-slate-400">平均視聴率</span><span className="tabular-nums">{v.retention != null ? `${v.retention.toFixed(1)}%` : "データ待ち"}</span></div>
      <div className="h-2 rounded-full bg-[#1a2440]"><div className="h-full rounded-full" style={{ width: `${Math.min(v.retention ?? 0, 100)}%`, background: SERIES[2] }} /></div></div>
    {v.keep && <KeepChart k={v.keep} />}
    {v.keywords.length > 0 && <div className="flex flex-wrap gap-1">{v.keywords.map((k) => <span key={k} className="rounded-full bg-[#1a2440] px-2 py-0.5 text-[11px] text-slate-300">{k}</span>)}</div>}</div>;
}
