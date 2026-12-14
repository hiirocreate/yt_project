"use client";
import Link from "next/link";
import { LegalLinks } from "./LegalLinks";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { Icon, Logo } from "@/components/Icon";

export const NAV = [
  { href: "/create", label: "動画を作る", icon: "plus", primary: true },
  { href: "/publish", label: "投稿待ち", icon: "upload" },
  { href: "/", label: "ダッシュボード", icon: "home", home: true },
  { href: "/videos", label: "動画一覧", icon: "film" },
  { href: "/analytics", label: "分析", icon: "chart" },
  { href: "/growth", label: "伸ばす(運用)", icon: "trend" },
  { href: "/characters", label: "キャラクター", icon: "user" },
  { href: "/genres", label: "ジャンル", icon: "folder" },
  { href: "/assets", label: "素材", icon: "music" },
  { href: "/budget", label: "AI予算", icon: "wallet" },
  { href: "/settings", label: "設定", icon: "gear" },
];

/** スマホ表示のスピードダイヤル: 右下のFABを押すと主要操作が下から展開する。デスクトップではサイドバーを使用。 */
export function SpeedDial({ badge = 0 }: { badge?: number }) {
  const [open, setOpen] = useState(false); const path = usePathname();
  useEffect(() => setOpen(false), [path]);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false); window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k); }, []);
  return (
    <div className="md:hidden">
      {open && <button aria-label="メニューを閉じる" className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm" onClick={() => setOpen(false)} />}
      <nav aria-label="クイックメニュー" className="fixed z-50 right-4 flex flex-col items-end gap-3 pointer-events-none" style={{ bottom: "calc(env(safe-area-inset-bottom) + 1rem)" }}>
        <ul className={`flex flex-col items-end gap-2.5 transition-all duration-200 origin-bottom-right ${open ? "opacity-100 scale-100 translate-y-0 pointer-events-auto" : "opacity-0 scale-90 translate-y-4 pointer-events-none invisible"}`} aria-hidden={!open}>
          {[...NAV].reverse().map((n, i) => (
            <li key={n.href} style={{ transitionDelay: open ? `${i * 25}ms` : "0ms" }}>
              <Link href={n.href} tabIndex={open ? 0 : -1} className="flex items-center gap-3">
                <span className="rounded-lg bg-slate-900/95 border border-slate-700 px-3 py-1.5 text-sm shadow">{n.label}</span>
                <span className={`grid place-items-center w-12 h-12 rounded-full shadow-lg ${n.primary ? "bg-[var(--acc)] text-black font-bold" : "bg-[#24304f]"}`}><Icon name={n.icon} className="w-5 h-5" /></span>
              </Link>
            </li>))}
        </ul>
        <button onClick={() => setOpen(!open)} aria-expanded={open} aria-label={open ? "メニューを閉じる" : "メニューを開く"}
          className="pointer-events-auto relative grid place-items-center w-16 h-16 rounded-full bg-[var(--acc)] text-black text-3xl font-bold shadow-2xl active:scale-95 transition-transform">
          <span className={`grid place-items-center transition-transform duration-200 ${open ? "rotate-45" : ""}`}><Icon name="plus" className="w-8 h-8" /></span>
          {badge > 0 && !open && <span className="absolute -top-1 -right-1 min-w-6 h-6 px-1 grid place-items-center rounded-full bg-rose-600 text-white text-xs">{badge}</span>}
        </button>
      </nav>
    </div>
  );
}

export function Sidebar({ badge = 0 }: { badge?: number }) {
  const path = usePathname();
  return (
    <aside className="hidden md:flex flex-col w-56 shrink-0 border-r border-[var(--line)] p-4 gap-1 sticky top-0 h-screen">
      <Link href="/" className="text-lg font-bold mb-4 flex items-center gap-2"><Logo className="w-8 h-8" />Short Video Factory</Link>
      <Link href="/" className={`flex items-center gap-2 px-3 py-2 rounded-lg ${path === "/" ? "bg-[#24304f]" : "hover:bg-[#1a2440]"}`}><Icon name="home" />ダッシュボード {badge > 0 && <span className="ml-1 rounded-full bg-rose-600 text-xs px-2">{badge}</span>}</Link>
      {NAV.filter((n) => !n.home).map((n) => <Link key={n.href} href={n.href} className={`flex items-center gap-2 px-3 py-2 rounded-lg ${n.primary ? "bg-[var(--acc)] text-black font-bold mt-1" : path.startsWith(n.href) ? "bg-[#24304f]" : "hover:bg-[#1a2440]"}`}><Icon name={n.icon} />{n.label}</Link>)}
      <div className="mt-auto space-y-2"><LegalLinks className="px-3" /><form action="/api/logout" method="post"><button className="px-3 py-2 text-sm text-slate-400 hover:text-white">ログアウト</button></form></div>
    </aside>
  );
}
