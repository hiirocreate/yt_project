import { notFound } from "next/navigation";
import { getDb } from "@/lib/db";
import { GENRE_META } from "@/lib/genreMeta";
import { getActivePrompt } from "@/lib/prompts";
import { ActionButton, GenreSettings, SourceForm } from "../../ui";

export const dynamic = "force-dynamic";
export default async function GenrePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params; const db = getDb(); const g = await db.get("genres", id); if (!g || g.deleted_at) notFound();
  const srcs = (await db.list("content_sources", { genre_id: id })).filter((s) => s.enabled);
  const prompt = await getActivePrompt(db, "script", id, String(g.script_prompt ?? ""));
  return <div className="space-y-6"><h1 className="text-xl font-bold">{String(g.name)} の設定</h1>
    <GenreSettings g={{ id, videos_per_day: Number(g.videos_per_day), post_times: ((g.post_times as string[]) ?? []).join(" "), subtitle_style: String(g.subtitle_style), script_prompt: prompt }} />
    <section className="space-y-2"><h2 className="font-bold">ネタ元</h2>
      {srcs.map((s) => <div key={s.id} className="bg-zinc-900 rounded p-2 text-sm flex justify-between"><span>{String(s.name)} ・ {String(s.source_type)} ・ {String(s.license ?? "ライセンス要確認")}<br /><span className="text-zinc-500">{String(s.url)}</span></span><ActionButton url={`/api/sources?id=${s.id}`} method="DELETE" label="外す" danger /></div>)}
      <SourceForm genreId={id} fields={GENRE_META[String(g.slug)] ?? []} /></section></div>;
}
