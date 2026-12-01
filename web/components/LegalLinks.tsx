import Link from "next/link";
/** アプリ紹介・プライバシーポリシー・利用規約へのリンク（ログイン不要の公開ページ）。 */
export const LEGAL = [["/about", "アプリについて"], ["/privacy", "プライバシーポリシー"], ["/terms", "利用規約"]] as const;
export function LegalLinks({ className = "" }: { className?: string }) {
  return <nav aria-label="公開ページ" className={`flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-400 ${className}`}>{LEGAL.map(([h, l]) => <Link key={h} href={h} className="underline hover:text-white">{l}</Link>)}</nav>;
}
