import type { ReactNode } from "react";
import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { Suspense } from "react";
import { NavProgress } from "@/components/NavProgress";
import { Sidebar, SpeedDial } from "@/components/SpeedDial";

export const dynamic = "force-dynamic";
export default async function AppShell({ children }: { children: ReactNode }) {
  const sb = await supabaseServer(); const { data: { user } } = await sb.auth.getUser(); if (!user) redirect("/login");
  const { data: me } = await sb.from("users").select("role").eq("id", user.id).maybeSingle();
  if (me?.role !== "admin") return <main className="min-h-screen grid place-items-center p-6 text-center"><div className="card p-6 max-w-sm"><h1 className="text-lg font-bold mb-2">管理者権限がありません</h1><p className="text-sm text-slate-400">このアカウントは管理者ではありません。管理者に権限付与を依頼してください。</p>
    <form action="/api/logout" method="post" className="mt-4"><button className="btn">ログアウト</button></form></div></main>;
  const [{ count: holds }, { count: pubs }] = await Promise.all([
    sb.from("video_projects").select("id", { count: "exact", head: true }).eq("status", "hold"),
    sb.from("publishing_jobs").select("id", { count: "exact", head: true }).in("status", ["needs_human", "tiktok_confirm_wait"]),
  ]);
  const badge = (holds ?? 0) + (pubs ?? 0);
  return <div className="md:flex min-h-screen"><Suspense><NavProgress /></Suspense><Sidebar badge={badge} /><main className="flex-1 min-w-0 p-4 md:p-8 pb-32 md:pb-8 max-w-5xl">{children}</main><SpeedDial badge={badge} /></div>;
}
