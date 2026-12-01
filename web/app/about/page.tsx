import type { Metadata } from "next";
export const metadata: Metadata = { title: "Short Video Factory" };
export default function Page() {
  return (
    <main style={{ maxWidth: 760, margin: "0 auto", padding: "24px 16px", lineHeight: 1.8, color: "#e5e7eb" }}>
      <h1 style={{ fontSize: 24, fontWeight: 700 }}>Short Video Factory</h1>
      <p>YouTube Shorts や TikTok 向けの短尺動画を、台本作成・音声合成・映像編集・投稿まで自動化する個人用ツールです。運営者本人のチャンネルに動画を投稿する目的でのみ使用します。</p>
      <ul style={{ listStyle: "disc", paddingLeft: 20 }}>
        <li>Google ドライブ: 制作した動画ファイルの保存（drive.file）</li>
        <li>YouTube: 運営者本人のチャンネルへの動画アップロード</li>
        <li>TikTok: 運営者本人のアカウントへの動画アップロード（最終投稿は本人が TikTok アプリで確認）</li>
      </ul>
      <p><a href="/privacy" style={{ textDecoration: "underline" }}>プライバシーポリシー</a> ／ <a href="/terms" style={{ textDecoration: "underline" }}>利用規約</a></p>
    </main>
  );
}
