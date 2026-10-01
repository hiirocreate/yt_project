import type { LLMProvider } from "@/lib/providers/types";
import { CAPS } from "@/lib/platform";

export type PostText = { title: string; description: string; hashtags: string[] };
/** SNS別タイトル/説明/ハッシュタグ（仕様79-80,44）。LLM失敗時は規則ベースで生成。出典クレジットを説明に挿入。 */
export async function postTexts(llm: LLMProvider | null, platform: keyof typeof CAPS, base: { title: string; summary: string; credits: string }): Promise<PostText> {
  const cap = CAPS[platform]; let r: Partial<PostText> = {};
  if (llm) { try { r = JSON.parse(await llm.complete(`${platform}向けのショート動画の${cap.titleMax}文字以内のタイトル、説明、ハッシュタグ${cap.tagMax}個以内をJSONで。{"title":"","description":"","hashtags":[]}\nテーマ:${base.title}\n要約:${base.summary}\n煽り過ぎず事実と創作を混同させない。`, { json: true })); } catch { /* fallback */ } }
  const tags = (r.hashtags?.length ? r.hashtags : cap.defaultTags).map((t) => (t.startsWith("#") ? t : `#${t}`)).slice(0, cap.tagMax);
  return { title: (r.title || base.title).slice(0, cap.titleMax), description: [r.description || base.summary.slice(0, 200), base.credits].filter(Boolean).join("\n\n").slice(0, cap.descMax), hashtags: tags };
}
export const creditsText = (rs: Record<string, unknown>[]) =>
  rs.length ? "Source:\n" + rs.map((s) => `${s.source_name}${s.source_author ? ` / Author: ${s.source_author}` : ""}${s.license ? ` / License: ${s.license}` : ""}`).join("\n") : "";
