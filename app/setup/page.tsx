import Link from "next/link";
import { getDb } from "@/lib/db";
import { ensureSeed, activeGenres, activeAccounts } from "@/lib/services";

export const dynamic = "force-dynamic";
export default async function Setup() {
  const db = getDb(); await ensureSeed(db);
  const [gs, as, vs, st] = await Promise.all([activeGenres(db), activeAccounts(db), db.list("voices"), db.list("settings")]);
  const steps: [string, string, boolean, string, string][] = [
    ["ジャンル", `${gs.length}個のジャンルが用意されています。追加・削除もできます。`, gs.length > 0, "/genres", "ジャンルを見る"],
    ["SNS", as.length ? `${as.length}件接続済み` : "YouTube / TikTok / Instagram を接続します（あとからでもOK）。", as.length > 0, "/accounts", "SNSを接続"],
    ["音声", vs.length ? `${vs.length}件登録済み` : "登録しなくても、初期設定の音声で動画を作れます。", true, "/assets", "音声を設定"],
    ["投稿設定", st.some((s) => s.key === "full_auto") ? "設定済み" : "自動運用のON/OFFや保存期間を決めます。", st.some((s) => s.key === "full_auto"), "/settings", "投稿設定へ"],
    ["完成", "準備ができたら「動画を作る」を押すだけです。", gs.length > 0, "/create", "動画を作る"]];
  return <div className="space-y-3"><h1 className="text-xl font-bold">初期設定</h1>
    {steps.map(([t, d, done, href, cta], i) => <div key={t} className="bg-zinc-900 rounded p-4 flex justify-between items-center gap-3"><div><div className="text-xs text-zinc-500">STEP {i + 1}</div><div className="font-bold">{done ? "✓ " : ""}{t}</div><p className="text-sm text-zinc-400">{d}</p></div><Link href={href} className="rounded bg-zinc-700 px-3 py-1 text-sm whitespace-nowrap">{cta}</Link></div>)}</div>;
}
