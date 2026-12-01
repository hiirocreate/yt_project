"use client";
import { useEffect, useState } from "react";

type BIPEvent = Event & { prompt: () => Promise<void>; userChoice?: Promise<{ outcome: string }> };
const KEY = "svf_install_dismissed_until";
const dismissed = () => { try { return Number(localStorage.getItem(KEY) || 0) > Date.now(); } catch { return false; } };

/** ホーム画面への追加の案内。×で14日間表示しない。Androidのブラウザが案内イベントを出さない場合はメニューからの手順を表示。 */
export function PwaRegister() {
  const [ev, setEv] = useState<BIPEvent | null>(null); const [show, setShow] = useState(false); const [help, setHelp] = useState(false); const [msg, setMsg] = useState("");
  useEffect(() => {
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
    const standalone = window.matchMedia("(display-mode: standalone)").matches;
    const h = (e: Event) => { e.preventDefault(); setEv(e as BIPEvent); if (!standalone && !dismissed()) setShow(true); };
    const done = () => { setShow(false); setEv(null); };
    window.addEventListener("beforeinstallprompt", h); window.addEventListener("appinstalled", done);
    return () => { window.removeEventListener("beforeinstallprompt", h); window.removeEventListener("appinstalled", done); };
  }, []);
  const close = () => { try { localStorage.setItem(KEY, String(Date.now() + 14 * 864e5)); } catch {} setShow(false); setHelp(false); };
  const install = async () => {
    if (!ev) { setHelp(true); return; }
    try { await ev.prompt(); const c = await ev.userChoice; setEv(null); if (c?.outcome === "accepted") setShow(false); else setMsg("追加はキャンセルされました"); }
    catch { setHelp(true); }
  };
  if (!show) return null;
  return <div role="dialog" aria-label="ホーム画面に追加" className="fixed left-3 right-3 z-[45] card p-3 shadow-xl md:left-auto md:w-80 md:bottom-4" style={{ bottom: "calc(env(safe-area-inset-bottom) + 6.5rem)" }}>
    <div className="flex items-center gap-3"><span className="text-sm flex-1">ホーム画面に追加すると、アプリのように使えます。</span>
      <button className="btn btn-acc" onClick={install}>追加</button><button className="btn" onClick={close} aria-label="閉じる">×</button></div>
    {help && <p className="text-xs text-slate-300 mt-2">Chromeの右上「︙」メニュー →「ホーム画面に追加」または「アプリをインストール」を選んでください。</p>}
    {msg && <p role="status" className="text-xs text-amber-300 mt-2">{msg}</p>}</div>;
}
