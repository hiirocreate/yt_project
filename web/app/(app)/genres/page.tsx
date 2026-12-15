import Link from "next/link";
import { supabaseServer } from "@/lib/supabase/server";
import { Badge } from "@/components/ui";
import { NewGenre } from "@/components/GenreForm";
import { LangBadge } from "@/components/LangNote";
import { langOf } from "@/lib/lang";

export default async function Genres() {
  const sb = await supabaseServer(); const { data } = await sb.from("genres").select("*").order("created_at");
  const active = (data ?? []).filter((g) => !g.archived_at); const archived = (data ?? []).filter((g) => g.archived_at);
  return <div><div className="flex items-center justify-between mb-4"><h1 className="text-xl font-bold">ジャンル</h1></div>
    <p className="text-sm text-slate-400 mb-3">ジャンルはいつでも追加・停止・アーカイブできます。設定は各ジャンルで独立しており、他のジャンルに影響しません。</p>
    <div className="space-y-2 mb-6">{active.map((g) => <Link key={g.id} href={`/genres/${g.id}`} className="card p-3 flex items-center justify-between hover:border-slate-500"><div><div className="font-medium">{g.name} <LangBadge lang={langOf(g)} /></div><div className="text-xs text-slate-400">{g.channel_name || "チャンネル名未設定"} ・ 月{g.monthly_target}本 ・ 投稿 {g.post_times.join(" / ")}</div></div><Badge s={g.enabled ? "connected" : "hold"} label={g.enabled ? "稼働中" : "停止中"} /></Link>)}</div>
    <NewGenre />
    {archived.length > 0 && <div className="mt-6"><h2 className="font-bold mb-2 text-slate-400">アーカイブ済み（過去の動画・データは保持されます）</h2>{archived.map((g) => <Link key={g.id} href={`/genres/${g.id}`} className="card p-3 flex justify-between mb-2 opacity-70"><span>{g.name}</span><span className="text-xs">復元する →</span></Link>)}</div>}</div>;
}
