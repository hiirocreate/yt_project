"use client";
import { useState } from "react";
import { Icon } from "./Icon";

/** TikTokの受信箱送信では説明文をAPIで渡せないため、ワンタップでコピーしてアプリに貼り付ける。 */
export function CopyText({ text, label }: { text: string; label: string }) {
  const [ok, setOk] = useState<boolean | null>(null);
  if (!text.trim()) return null;
  return <button type="button" className="btn inline-flex items-center gap-1.5" onClick={async () => {
    try { await navigator.clipboard.writeText(text); setOk(true); }
    catch { const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select(); const r = document.execCommand("copy"); t.remove(); setOk(r); }
    setTimeout(() => setOk(null), 2500); }}>
    <Icon name={ok ? "check" : "note"} />{ok ? "コピーしました" : ok === false ? "コピーできませんでした" : label}</button>;
}
