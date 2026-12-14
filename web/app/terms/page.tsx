import type { Metadata } from "next";
import Link from "next/link";
import { LEGAL } from "@/components/LegalLinks";
import { Logo } from "@/components/Icon";
export const metadata: Metadata = { title: "利用規約" };
export default function Page() {
  return (
    <main style={{ maxWidth: 760, margin: "0 auto", padding: "24px 16px", lineHeight: 1.8, color: "#e5e7eb" }}>
      <nav aria-label="PublicNav" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm mb-6 pb-3 border-b border-[var(--line)]"><Link href="/" className="font-bold mr-auto inline-flex items-center gap-2"><Logo className="w-6 h-6" />Short Video Factory</Link>{LEGAL.map(([h, l]) => <Link key={h} href={h} className="underline text-slate-300 hover:text-white">{l}</Link>)}</nav>
      <h1 style={{ fontSize: 24, fontWeight: 700 }}>利用規約</h1>
      <p>本サービス（Short Video Factory）は運営者が自身のチャンネル運用のために使用する個人用ツールです。運営者が許可した利用者のみが使用できます。</p>
      <ol style={{ listStyle: "decimal", paddingLeft: 20 }}>
        <li>本サービスは YouTube API サービスを使用します。利用者は <a href="https://www.youtube.com/t/terms" target="_blank" rel="noreferrer" style={{ textDecoration: "underline" }}>YouTube 利用規約</a>に同意し、<a href="https://policies.google.com/privacy" target="_blank" rel="noreferrer" style={{ textDecoration: "underline" }}>Google プライバシーポリシー</a>が適用されることを了承します。</li>
        <li>利用者は、連携先サービス（YouTube、TikTok、Google ドライブ等）の利用規約・ポリシーを遵守します。</li>
        <li>本サービスで制作・投稿するコンテンツの権利処理と責任は、運営者が負います。</li>
        <li>本サービスは現状有姿で提供され、動作や結果を保証しません。</li>
        <li>運営者は、事前の通知なく本サービスを変更・停止できます。</li>
      </ol>
      <p>連絡先: {process.env.NEXT_PUBLIC_CONTACT_EMAIL ?? "（運営者のメールアドレス）"}</p>
      <p style={{ opacity: .7 }}>最終更新日: 2026年12月1日</p>
    </main>
  );
}
