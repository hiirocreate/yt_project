import type { Db } from "@/lib/db/types";
/** 有効なプロンプト版（仕様163）。無ければジャンル設定のカスタム文を使う。 */
export async function getActivePrompt(db: Db, agent: string, genreId: string, fallback = "") {
  const v = (await db.list("prompt_versions", { agent_name: agent, genre_id: genreId, active: true })).sort((a, b) => Number(b.version) - Number(a.version))[0];
  return v ? String(v.prompt) : fallback;
}
/** 新版を追加して有効化し、旧版は無効化（履歴は残す）。採用操作からのみ呼ぶ。 */
export async function addPromptVersion(db: Db, agent: string, genreId: string, prompt: string) {
  const all = await db.list("prompt_versions", { agent_name: agent, genre_id: genreId });
  for (const p of all.filter((x) => x.active)) await db.update("prompt_versions", p.id, { active: false });
  return db.insert("prompt_versions", { agent_name: agent, genre_id: genreId, version: all.length + 1, prompt, active: true });
}
