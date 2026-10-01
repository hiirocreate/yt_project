import "./globals.css";
import Link from "next/link";
import type { ReactNode } from "react";

export const metadata = { title: "ショート動画 自動運営" };
const nav = [["/", "ホーム"], ["/create", "動画を作る"], ["/genres", "ジャンル"], ["/accounts", "SNS"], ["/analytics", "分析"], ["/improve", "改善案"], ["/assets", "素材"], ["/providers", "サービス"], ["/settings", "設定"], ["/logs", "ログ"], ["/setup", "初期設定"]];

export default function Root({ children }: { children: ReactNode }) {
  return (
    <html lang="ja"><body className="bg-zinc-950 text-zinc-100 min-h-screen">
      <header className="border-b border-zinc-800 px-6 py-3 flex gap-5 text-sm">
        {nav.map(([h, l]) => <Link key={h} href={h} className="hover:text-white text-zinc-400">{l}</Link>)}
      </header>
      <main className="max-w-4xl mx-auto p-6">{children}</main>
    </body></html>
  );
}
