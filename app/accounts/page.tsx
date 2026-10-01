import { getDb } from "@/lib/db";
import { activeAccounts } from "@/lib/services";
import { connState } from "@/lib/oauth/providers";
import { ActionButton } from "../ui";
import { YT_DAILY_UNITS } from "@/lib/publish/quota";

export const dynamic = "force-dynamic";
const LABEL = { connected: "接続済み", expiring: "認証期限間近", expired: "認証切れ", disconnected: "未接続" } as const;
export default async function Accounts({ searchParams }: { searchParams: Promise<{ error?: string; connected?: string }> }) {
  const q = await searchParams; const db = getDb(); const as = await activeAccounts(db); const gs = (await db.list("genres")).filter((g) => !g.deleted_at);
  const used = Number((await db.list("settings", { key: `yt_units_${new Date().toISOString().slice(0, 10)}` }))[0]?.value ?? 0);
  return <div className="space-y-3"><h1 className="text-xl font-bold">SNSアカウント</h1>
    {q.connected && <p className="text-green-400 text-sm">接続しました。</p>}
    {q.error && <p className="text-red-400 text-sm">接続できませんでした。もう一度「接続」を押してください。</p>}
    {as.map((a) => { const s = connState(a); return <div key={a.id} className="bg-zinc-900 rounded p-4 flex items-center justify-between">
      <div><div>{String(a.display_name)}</div><div className="text-sm text-zinc-400">{String(a.platform)} ・ {LABEL[s]} ・ 投稿: {({ auto: "自動", review: "確認後", none: "しない" } as Record<string, string>)[String(a.post_mode)]}</div></div>
      <div className="flex gap-1 flex-wrap justify-end">{(["auto", "review", "none"] as const).map((m) => <ActionButton key={m} url="/api/accounts" method="PATCH" body={{ id: a.id, post_mode: m }} label={{ auto: "自動投稿", review: "確認後", none: "投稿しない" }[m] + (a.post_mode === m ? " ✓" : "")} />)}<ActionButton url="/api/accounts" method="PATCH" body={{ id: a.id, status: a.status === "paused" ? "connected" : "paused" }} label={a.status === "paused" ? "再開" : "停止"} />{gs.map((g) => <ActionButton key={g.id} url="/api/accounts" method="PATCH" body={{ id: a.id, genre_id: g.id }} label={String(g.name) + (a.genre_id === g.id ? " ✓" : "")} />)}{s !== "connected" && <a href={`/api/oauth/start?platform=${a.platform}`} className="rounded bg-zinc-700 px-3 py-1 text-sm">再接続</a>}<ActionButton url={`/api/accounts?id=${a.id}`} method="DELETE" label="削除" danger /></div></div>; })}
    <div className="flex gap-2">{(["youtube", "tiktok", "instagram"] as const).map((p) => <a key={p} href={`/api/oauth/start?platform=${p}`} className="rounded bg-red-600 px-4 py-2 text-sm">{p} を接続</a>)}</div>
    <p className="text-sm text-zinc-300">YouTube 本日の利用枠: 使用 {used} / {YT_DAILY_UNITS}（目安）。不足時は投稿を延期します。</p>
    <p className="text-sm text-amber-400">TikTokはAPI審査が完了するまで、非公開(PRIVATE)での投稿のみになります。</p>
    <p className="text-sm text-amber-400">YouTubeは未審査のAPIプロジェクトだと、アップロード動画の公開に制限がかかる場合があります。</p></div>;
}
