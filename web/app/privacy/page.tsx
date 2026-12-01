import type { Metadata } from "next";
import Link from "next/link";
import { LEGAL } from "@/components/LegalLinks";
export const metadata: Metadata = { title: "プライバシーポリシー" };
export default function Page() {
  return (
    <main style={{ maxWidth: 760, margin: "0 auto", padding: "24px 16px", lineHeight: 1.8, color: "#e5e7eb" }}>
      <nav aria-label="PublicNav" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm mb-6 pb-3 border-b border-[var(--line)]"><Link href="/" className="font-bold mr-auto">🎬 Short Video Factory</Link>{LEGAL.map(([h, l]) => <Link key={h} href={h} className="underline text-slate-300 hover:text-white">{l}</Link>)}</nav>
      <h1 style={{ fontSize: 24, fontWeight: 700 }}>プライバシーポリシー</h1>
      <p>本サービス（Short Video Factory）は、運営者本人が自身のチャンネル向けに動画を制作・投稿するための個人用の管理ツールです。一般公開のサービスではなく、運営者が許可した利用者のみが使用します。</p>
      <h2 style={{ fontWeight: 700, marginTop: 16 }}>取得する情報</h2>
      <ul style={{ listStyle: "disc", paddingLeft: 20 }}>
        <li>ログイン用のメールアドレス（Supabase 認証で管理）</li>
        <li>Google アカウント連携で得られる認可トークン（Google ドライブへのファイル保存、YouTube への動画アップロードの目的のみ）</li>
        <li>TikTok アカウント連携で得られる認可トークン（動画のアップロードの目的のみ）</li>
        <li>制作した動画・台本・設定・実行ログ</li>
      </ul>
      <h2 style={{ fontWeight: 700, marginTop: 16 }}>利用目的</h2>
      <p>動画の制作、Google ドライブへの保存、YouTube／TikTok への投稿、および本ツールの運用・不具合調査のためだけに使用します。広告やマーケティング目的での利用、第三者への販売・提供は行いません。</p>
      <h2 style={{ fontWeight: 700, marginTop: 16 }}>Google ユーザーデータの扱い</h2>
      <p>本サービスによる Google API から受け取った情報の使用および他アプリへの転送は、限定的使用の要件を含む Google API サービスのユーザーデータに関するポリシーに準拠します。取得するのは、本サービスが作成したファイルへのアクセス（drive.file）と YouTube への動画アップロード権限に限ります。</p>
      <h2 style={{ fontWeight: 700, marginTop: 16 }}>保管とセキュリティ</h2>
      <p>認可トークンは AES-256-GCM で暗号化して保管し、管理者以外は読み出せません。通信は HTTPS で保護します。</p>
      <h2 style={{ fontWeight: 700, marginTop: 16 }}>第三者への提供・外部サービス</h2>
      <p>制作のため、Supabase、Vercel、GitHub、Google（Drive／YouTube／Gemini）、Groq、TikTok などの外部サービスに必要最小限のデータを送信します。これ以外の第三者へは提供しません。</p>
      <h2 style={{ fontWeight: 700, marginTop: 16 }}>連携の解除とデータ削除</h2>
      <p>Google アカウントの「サードパーティによるアクセス」から、いつでも本サービスの連携を解除できます。TikTok も同様にアプリ側の設定から解除できます。保存データの削除を希望する場合は、下記の連絡先までご連絡ください。</p>
      <h2 style={{ fontWeight: 700, marginTop: 16 }}>連絡先</h2>
      <p>{process.env.NEXT_PUBLIC_CONTACT_EMAIL ?? "（運営者のメールアドレス）"}</p>
      <p style={{ opacity: .7 }}>最終更新日: 2026年12月1日</p>
    </main>
  );
}
