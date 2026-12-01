import { PUB_STATUS } from "@/lib/labels";
const ACTIVE = ["publishing", "api_transfer_wait", "tiktok_transferring", "tiktok_confirm_wait", "tiktok_post_wait"];
export const isPublishing = (s: string) => ACTIVE.includes(s);
/** 投稿の進み具合(%)バー。 */
export function PublishBar({ status, progress }: { status: string; progress?: number | null }) {
  const pct = status === "published" ? 100 : Math.max(isPublishing(status) ? 3 : 0, progress ?? 0);
  if (!isPublishing(status) && status !== "published") return null;
  return <div className="mt-2" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="投稿の進み具合">
    <div className="h-2 rounded-full bg-slate-800 overflow-hidden"><div className={`h-full transition-all duration-700 ${status === "published" ? "bg-emerald-500" : "bg-sky-400"}`} style={{ width: `${pct}%` }} /></div>
    <div className="text-xs text-slate-300 mt-1">{pct}% ・ {status === "tiktok_confirm_wait" ? "TikTokアプリで投稿を確定してください" : PUB_STATUS[status] ?? status}</div></div>;
}
