import { getDb } from "@/lib/db";
import { activeAccounts } from "@/lib/services";
import { connState } from "@/lib/oauth/providers";
import { ActionButton } from "../ui";

export const dynamic = "force-dynamic";
const LABEL = { connected: "接続済み", expiring: "認証期限間近", expired: "認証切れ", disconnected: "未接続" } as const;
export default async function Accounts({ searchParams }: { searchParams: Promise<{ error?: string; connected?: string }> }) {
  const q = await searchParams; const as = await activeAccounts(getDb());
  return <div className="space-y-3"><h1 className="text-xl font-bold">SNSアカウント</h1>
    {q.connected && <p className="text-green-400 text-sm">接続しました。</p>}
    {q.error && <p className="text-red-400 text-sm">接続できませんでした。もう一度「接続」を押してください。</p>}
    {as.map((a) => { const s = connState(a); return <div key={a.id} className="bg-zinc-900 rounded p-4 flex items-center justify-between">
      <div><div>{String(a.display_name)}</div><div className="text-sm text-zinc-400">{String(a.platform)} ・ {LABEL[s]} ・ 投稿: {({ auto: "自動", review: "確認後", none: "しない" } as Record<string, string>)[String(a.post_mode)]}</div></div>
      <div className="flex gap-2">{s !== "connected" && <a href={`/api/oauth/start?platform=${a.platform}`} className="rounded bg-zinc-700 px-3 py-1 text-sm">再接続</a>}<ActionButton url={`/api/accounts?id=${a.id}`} method="DELETE" label="削除" danger /></div></div>; })}
    <div className="flex gap-2">{(["youtube", "tiktok", "instagram"] as const).map((p) => <a key={p} href={`/api/oauth/start?platform=${p}`} className="rounded bg-red-600 px-4 py-2 text-sm">{p} を接続</a>)}</div>
    <p className="text-sm text-amber-400">TikTokはAPI審査が完了するまで、非公開(PRIVATE)での投稿のみになります。</p>
    <p className="text-sm text-amber-400">YouTubeは未審査のAPIプロジェクトだと、アップロード動画の公開に制限がかかる場合があります。</p></div>;
}
