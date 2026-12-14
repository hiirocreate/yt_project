import { notFound } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { GenreForm } from "@/components/GenreForm";
export default async function GenrePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params; const sb = await supabaseServer(); const { data: g } = await sb.from("genres").select("*").eq("id", id).maybeSingle(); if (!g) notFound();
  const { data: chars } = await sb.from("characters").select("id,name,genre_ids").is("archived_at", null);
  const { data: others } = await sb.from("genres").select("*").neq("id", id).is("archived_at", null).order("created_at");
  const { data: chans } = await sb.from("channels").select("genre_id,platform,display_name").is("archived_at", null).in("status", ["connected", "expiring"]);
  return <div><h1 className="text-xl font-bold mb-4">{g.name} の設定</h1><GenreForm g={g} characters={chars ?? []} genres={(others ?? []).map((o) => ({ id: o.id, name: o.name, shared: !!o.publish_genre_id }))} channels={chans ?? []} /></div>;
}
