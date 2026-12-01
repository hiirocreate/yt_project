"use client";
import { useEffect } from "react";

/** 画面の表示エラー: 内容(コード)を表示し、再読み込みできるようにする。 */
export default function Error({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => { console.error(error); }, [error]);
  return <div role="alert" className="card p-5 max-w-lg"><h1 className="font-bold text-lg mb-2">画面を表示できませんでした</h1>
    <p className="text-sm text-slate-300 mb-2">一時的な問題の可能性があります。再読み込みしても直らない場合は、下の内容を伝えてください。</p>
    <pre className="text-xs bg-slate-900 rounded p-2 whitespace-pre-wrap break-words mb-3">{error.message || "(詳細なし)"}{error.digest ? `\nコード: ${error.digest}` : ""}</pre>
    <div className="flex gap-2"><button className="btn btn-acc" onClick={() => reset()}>もう一度読み込む</button><a className="btn" href="/">ダッシュボードへ</a></div></div>;
}
