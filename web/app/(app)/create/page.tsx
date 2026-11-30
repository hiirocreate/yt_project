import { supabaseServer } from "@/lib/supabase/server";
import { CreateForm } from "@/components/CreateForm";
export default async function Create() {
  const sb = await supabaseServer(); const { data: genres } = await sb.from("genres").select("id,name").is("archived_at", null).eq("enabled", true).order("created_at");
  return <div><h1 className="text-xl font-bold mb-1">動画を作る</h1><p className="text-sm text-slate-400 mb-4">ジャンルを選んで「作る」を押すだけです。企画から台本・音声・編集まで自動で進みます。</p><CreateForm genres={genres ?? []} /></div>;
}
