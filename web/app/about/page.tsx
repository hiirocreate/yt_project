import type { Metadata } from "next";
import Link from "next/link";
import { LEGAL } from "@/components/LegalLinks";
import { Logo } from "@/components/Icon";
export const metadata: Metadata = { title: "Short Video Factory" };
export default function Page() {
  return (
    <main style={{ maxWidth: 760, margin: "0 auto", padding: "24px 16px", lineHeight: 1.8, color: "#e5e7eb" }}>
      <nav aria-label="PublicNav" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm mb-6 pb-3 border-b border-[var(--line)]"><Link href="/" className="font-bold mr-auto inline-flex items-center gap-2"><Logo className="w-6 h-6" />Short Video Factory</Link>{LEGAL.map(([h, l]) => <Link key={h} href={h} className="underline text-slate-300 hover:text-white">{l}</Link>)}</nav>
      <h1 style={{ fontSize: 24, fontWeight: 700 }}>Short Video Factory</h1>
      <p>YouTube Shorts や TikTok 向けの短尺動画を、台本作成・音声合成・映像編集・投稿まで自動化する個人用ツールです。運営者本人のチャンネルに動画を投稿する目的でのみ使用します。</p>
      <ul style={{ listStyle: "disc", paddingLeft: 20 }}>
        <li>Google ドライブ: 制作した動画ファイルの保存（drive.file）</li>
        <li>YouTube: 運営者本人のチャンネルへの動画アップロード</li>
        <li>TikTok: 運営者本人のアカウントへの動画アップロード（最終投稿は本人が TikTok アプリで確認）</li>
      </ul>
      <p style={{ marginTop: 12, padding: "8px 12px", border: "1px solid #334155", borderRadius: 10 }}>本サービスは <b>YouTube API サービス</b>を使用しています（This app uses YouTube API Services）。<a href="https://www.youtube.com/t/terms" target="_blank" rel="noreferrer" style={{ textDecoration: "underline" }}>YouTube 利用規約</a> ／ <a href="https://policies.google.com/privacy" target="_blank" rel="noreferrer" style={{ textDecoration: "underline" }}>Google プライバシーポリシー</a></p>
      <p><a href="/privacy" style={{ textDecoration: "underline" }}>プライバシーポリシー</a> ／ <a href="/terms" style={{ textDecoration: "underline" }}>利用規約</a></p>
    </main>
  );
}
