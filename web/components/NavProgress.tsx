"use client";
import { useEffect, useState } from "react";
import { usePathname, useSearchParams } from "next/navigation";

/** ページ遷移中に画面上部へ細い進捗バーを表示する（リンクを押した瞬間に反応させ、重く感じさせない）。 */
export function NavProgress() {
  const path = usePathname(); const qs = useSearchParams().toString(); const [on, setOn] = useState(false);
  useEffect(() => setOn(false), [path, qs]);
  useEffect(() => {
    const click = (e: MouseEvent) => {
      const a = (e.target as HTMLElement).closest("a"); if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || a.target === "_blank") return;
      const u = new URL(a.href, location.href); if (u.origin !== location.origin || (u.pathname === location.pathname && u.search === location.search)) return; setOn(true);
    };
    document.addEventListener("click", click); const t = on ? setTimeout(() => setOn(false), 15000) : undefined; return () => { document.removeEventListener("click", click); if (t) clearTimeout(t); };
  }, [on]);
  return on ? <div role="progressbar" aria-label="読み込み中" className="fixed top-0 left-0 right-0 z-[60] h-1 overflow-hidden"><div className="navbar h-full w-1/3 bg-[var(--acc)]" /></div> : null;
}
