import Link from "next/link";
import { supabaseServer } from "@/lib/supabase/server";
import { Badge } from "@/components/ui";
import { CHAR_STATUS } from "@/lib/labels";
import { NewCharacter } from "@/components/CharacterPanel";

export default async function Characters() {
  const sb = await supabaseServer(); const [{ data: chars }, { data: genres }] = await Promise.all([sb.from("characters").select("id,code,name,status,genre_ids,current_version_id,archived_at").order("created_at"), sb.from("genres").select("id,name").is("archived_at", null)]);
  const gname = (ids: string[]) => ids.map((i) => genres?.find((g) => g.id === i)?.name).filter(Boolean).join("、") || "未割り当て";
  return <div><h1 className="text-xl font-bold mb-1">キャラクター</h1><p className="text-sm text-slate-400 mb-4">AI VTuber型の解説キャラクターを管理します。イラストはChatGPTで生成し、ダウンロードして登録してください（自動取得はしません）。</p>
    {(() => { const live = (chars ?? []).filter((c) => !c.archived_at); const ready = live.filter((c) => c.status === "approved" && c.current_version_id && (c.genre_ids ?? []).length);
      const issues = live.filter((c) => !ready.includes(c)).map((c) => `${c.name}: ${c.status === "review" ? "モデルが「確認待ち」です。詳細ページの「3. 版の確認と承認」で『承認して使う』を押してください" : c.status === "modeling" ? "モデル化の処理中です" : c.status === "draft" ? "元イラストの登録とモデル化が必要です" : !(c.genre_ids ?? []).length ? "使うチャンネル(ジャンル)が未選択です" : "承認済みの版がありません"}`);
      return issues.length > 0 && <div role="alert" className="card p-3 mb-4 border-amber-600/60 text-sm"><b>動画に登場しないキャラクターがあります</b><ul className="list-disc pl-5 mt-1 space-y-1 text-slate-300">{issues.map((t) => <li key={t}>{t}</li>)}</ul>
        <p className="text-xs text-slate-400 mt-2">登場条件: ①承認済み ②使うチャンネル(ジャンル)を選択済み。条件を満たした後に作る動画から登場します。作成済みの動画は、動画詳細の「再編集」で後から登場させられます。</p></div>; })()}
    <div className="space-y-2 mb-6">{(chars ?? []).filter((c) => !c.archived_at).map((c) => <Link key={c.id} href={`/characters/${c.id}`} className="card p-3 flex items-center justify-between hover:border-slate-500"><div><div className="font-medium">{c.name} <span className="text-xs text-slate-500">{c.code}</span></div><div className="text-xs text-slate-400">使用ジャンル: {gname(c.genre_ids)}</div></div><Badge s={c.status} label={CHAR_STATUS[c.status]} /></Link>)}
      {(chars ?? []).length === 0 && <p className="text-sm text-slate-400">まだキャラクターがいません。</p>}</div><NewCharacter genres={genres ?? []} /></div>;
}
