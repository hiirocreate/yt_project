const steps = [["ジャンル", "4つのジャンルを確認します（あとで追加・削除できます）。"], ["SNS", "YouTube / TikTok / Instagram を接続します。"], ["音声", "初期設定のままで動画を作れます。"], ["投稿設定", "本数・時間・投稿方法を決めます。"], ["完成", "「動画を作る」を押すだけです。"]];
export default function Setup() {
  return <div className="space-y-3"><h1 className="text-xl font-bold">初期設定</h1>
    {steps.map(([t, d], i) => <div key={t} className="bg-zinc-900 rounded p-4"><div className="text-xs text-zinc-500">STEP {i + 1}</div><div className="font-bold">{t}</div><p className="text-sm text-zinc-400">{d}</p></div>)}</div>;
}
