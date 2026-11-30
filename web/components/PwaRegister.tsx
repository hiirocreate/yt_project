"use client";
import { useEffect, useState } from "react";

type BIPEvent = Event & { prompt: () => Promise<void> };
export function PwaRegister() {
  const [ev, setEv] = useState<BIPEvent | null>(null); const [hidden, setHidden] = useState(false);
  useEffect(() => {
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
    const h = (e: Event) => { e.preventDefault(); setEv(e as BIPEvent); }; window.addEventListener("beforeinstallprompt", h); return () => window.removeEventListener("beforeinstallprompt", h);
  }, []);
  if (!ev || hidden || window.matchMedia("(display-mode: standalone)").matches) return null;
  return <div className="fixed left-3 right-3 bottom-24 md:bottom-4 md:left-auto md:w-80 z-40 card p-3 flex items-center gap-3 shadow-xl">
    <span className="text-sm flex-1">ホーム画面に追加すると、アプリのように使えます。</span>
    <button className="btn btn-acc" onClick={async () => { await ev.prompt(); setEv(null); }}>追加</button><button className="btn" onClick={() => setHidden(true)} aria-label="閉じる">×</button></div>;
}
