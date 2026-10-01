import { getDb } from "@/lib/db";
import { getSetting } from "@/lib/scheduler";
import { SettingsForm } from "../ui";

export const dynamic = "force-dynamic";
export default async function Settings() {
  const db = getDb();
  return <div className="space-y-4"><h1 className="text-xl font-bold">設定</h1>
    <SettingsForm init={{ full_auto: (await getSetting(db, "full_auto")) === "true", retention_days: Number((await getSetting(db, "retention_days")) || 30), default_duration: (await getSetting(db, "default_duration")) || "auto" }} />
    <p className="text-xs text-zinc-500">動画の保存期間を過ぎると動画ファイルのみ削除されます（台本・出典・分析は残ります）。</p></div>;
}
