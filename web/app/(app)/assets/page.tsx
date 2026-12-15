import { ActionButton } from "@/components/ui";
import { supabaseServer } from "@/lib/supabase/server";
import { AssetUpload } from "@/components/AssetUpload";
import { Badge, Section } from "@/components/ui";

const KIND: Record<string, string> = { bgm: "BGM", sfx: "効果音", background: "背景", transition: "トランジション", font: "フォント", overlay: "オーバーレイ", illustration: "イラスト", motion: "モーショングラフィックス", video: "動画", image: "画像", license_doc: "ライセンス文書" };
export default async function Assets() {
  const sb = await supabaseServer(); const { data } = await sb.from("assets").select("*, asset_licenses(*)").is("archived_at", null).order("created_at", { ascending: false }).limit(200); const rows = (data ?? []) as any[];
  const ok = (l: any) => l && l.commercial_ok === true && l.youtube_ok === true && l.tiktok_ok === true;
  return <div><h1 className="text-xl font-bold mb-1">素材ライブラリ</h1><div className="card p-3 mb-4 text-sm space-y-2"><b>フリー素材を自動で集める</b><p className="text-slate-400 text-xs">Freesoundから<b>CC0（商用利用可・クレジット不要）</b>の効果音とBGMだけを集めて登録します（毎週自動・不足分だけ）。GitHub Secretsに <code>FREESOUND_API_KEY</code>（無料）が必要です。DOVA-SYNDROME・効果音ラボ・甘茶の音楽工房など他サイトの素材は、規約を確認してこのページから手動で登録してください（効果音は「驚き_」「決定_」「疑問_」などの名前で登録すると場面に合わせて使われます）。</p><ActionButton url="/api/assets/collect" label="今すぐ集める" done="開始しました（数分後に再読み込み）" /></div><p className="text-sm text-slate-400 mb-4">共通素材はここで一元管理します（動画ごとに複製しません）。ライセンスが確認できない素材は自動では使われません。</p>
    <Section title="素材を追加"><AssetUpload /></Section>
    <Section title={`登録済み（${rows.length}）`}><div className="space-y-2">{rows.map((a) => { const l = a.asset_licenses; return <div key={a.id} className="card p-3 text-sm"><div className="flex justify-between gap-2"><span className="font-medium truncate">{a.name}</span><Badge s={ok(l) ? "connected" : "hold"} label={ok(l) ? "使用可" : "要確認"} /></div>
      <div className="text-xs text-slate-400">{(a.tags ?? []).includes("thumbnail") ? "サムネイル素材" : KIND[a.kind] ?? a.kind} ・ {a.source ?? "-"} ・ {l?.license_name ?? "ライセンス不明"}{a.mood ? ` ・ ${a.mood}` : ""}{l?.expires_at ? ` ・ 期限 ${l.expires_at.slice(0, 10)}` : ""}</div>{!ok(l) && <div className="text-xs text-amber-300">注意: 商用利用/YouTube/TikTokの可否が未確認のため、自動では使用しません。</div>}</div>; })}
      {rows.length === 0 && <p className="text-sm text-slate-400">まだ素材がありません。動画の制作時に、自作BGM・効果音とストック動画が自動登録されます。</p>}</div></Section></div>;
}
