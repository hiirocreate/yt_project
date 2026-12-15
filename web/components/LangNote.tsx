import { SHORT } from "@/lib/lang";

/** 外国語の動画: 言語バッジ＋日本語訳(管理用の注釈)。日本語の動画では何も出さない。 */
export function LangBadge({ lang }: { lang: string }) {
  if (!lang || lang === "ja") return null;
  return <span className="inline-block shrink-0 rounded-full bg-sky-900/70 text-sky-200 px-2 py-0.5 text-[11px] align-middle">{SHORT[lang] ?? lang}</span>;
}
export function JaNote({ lang, topic }: { lang: string; topic?: any }) {
  if (!lang || lang === "ja") return null;
  const t = topic?.title_ja; const s = topic?.summary_ja;
  if (!t && !s) return <p className="text-xs text-slate-500">（外国語の動画です。日本語訳は台本ができると表示されます）</p>;
  return <p className="text-xs text-slate-400">{t ? <>日本語訳: {t}</> : null}{s ? <span className="block">内容: {s}</span> : null}</p>;
}
