import { ActionButton } from "./ui";
import { Icon } from "@/components/Icon";

type Fail = { name: string; detail?: string };
const RENDER_FIX = ["字幕の欠落", "映像の破損", "音量", "映像と音声の同期", "黒画面", "無音", "キャラ"];
const SCRIPT_FIX = ["動画尺", "台本", "事実", "類似", "出典"];

/** 確認待ちの動画: 原因を分かりやすく表示し、原因に合ったやり直し方法を「おすすめ」として先頭に出す(スマホでも押しやすい縦並び)。 */
export function HoldPanel({ p }: { p: Record<string, any> }) {
  const id = p.id as string; const detail = (p.hold_detail ?? {}) as Record<string, any>;
  const fails: Fail[] = Array.isArray(detail.failed) ? detail.failed : [];
  const text = [p.hold_reason ?? "", ...fails.map((f) => f.name)].join(" ");
  const rec = SCRIPT_FIX.some((k) => text.includes(k)) ? "regenerate" : RENDER_FIX.some((k) => text.includes(k)) ? "rerender" : text.includes("誤読") ? "resume" : "resume";
  const opts = [
    ...(p.stage === "qc" && p.final_drive_file_id ? [{ k: "override", icon: "check", title: "確認したのでこのまま通す", desc: "動画を見て問題ないと判断した場合。記録が残ります", url: `/api/projects/${id}/action`, body: { action: "qc_override" }, confirm: "不合格の項目を確認しました。このまま投稿の準備に進めますか？" }] : []),
    { k: "regenerate", icon: "note", title: "台本から作り直す", desc: "尺不足・内容の問題など。今回の原因をAIに伝えてから書き直します", url: `/api/projects/${id}/action`, body: { action: "regenerate" }, confirm: "原因を踏まえて台本から作り直します（音声・編集もやり直し）。よろしいですか？" },
    { k: "rerender", icon: "clapper", title: "編集からやり直す", desc: "字幕・音量・映像・キャラ表示の問題など。台本と音声はそのまま", url: `/api/projects/${id}/action`, body: { action: "rerender" }, confirm: "編集から作り直します。よろしいですか？" },
    { k: "resume", icon: "redo", title: "この工程をもう一度実行", desc: text.includes("誤読") ? "設定の読み辞書に正しい読みを登録してから押してください" : "一時的なエラーや設定を直した後に", url: `/api/projects/${id}/resume`, body: undefined, confirm: undefined },
  ].sort((a, b) => (a.k === rec ? -1 : b.k === rec ? 1 : 0));
  return <div role="alert" className="card p-4 mb-4 border-amber-600/60 space-y-3">
    <div><b className="text-amber-200">確認が必要です</b><p className="text-sm mt-1">{p.hold_reason}</p></div>
    {fails.length > 0 && <ul className="text-sm space-y-1">{fails.map((f, i) => <li key={i} className="flex gap-2"><Icon name="x" className="w-4 h-4 mt-0.5 text-rose-300" /><span><b>{f.name}</b>{f.detail ? <span className="text-slate-400"> — {f.detail}</span> : null}</span></li>)}</ul>}
    <div className="space-y-2">{opts.map((o) => <div key={o.k}>
      <ActionButton wide url={o.url} body={o.body} acc={o.k === rec} confirm={o.confirm} done="開始しました"
        label={<span className="flex flex-col items-start gap-0.5"><span className="font-bold inline-flex items-center gap-1.5"><Icon name={o.icon} />{o.title}{o.k === rec && <span className="ml-2 text-[11px] rounded-full bg-black/25 px-2 py-0.5 align-middle">おすすめ</span>}</span><span className="text-xs font-normal opacity-80">{o.desc}</span></span>} /></div>)}</div>
    {Object.keys(detail).length > 0 && <details className="text-xs text-slate-400"><summary className="cursor-pointer">詳しい情報</summary><pre className="whitespace-pre-wrap break-words max-h-40 overflow-auto mt-1">{JSON.stringify(detail, null, 1)}</pre></details>}
  </div>;
}
