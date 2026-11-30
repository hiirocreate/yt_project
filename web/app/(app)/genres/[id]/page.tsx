import { notFound } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { GenreForm } from "@/components/GenreForm";
export default async function GenrePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params; const sb = await supabaseServer(); const { data: g } = await sb.from("genres").select("*").eq("id", id).maybeSingle(); if (!g) notFound();
  const { data: chars } = await sb.from("characters").select("id,name,genre_ids").is("archived_at", null);
  return <div><h1 className="text-xl font-bold mb-4">{g.name} の設定</h1><GenreForm g={g} characters={chars ?? []} /></div>;
}
