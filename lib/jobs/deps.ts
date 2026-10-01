import type { Db } from "@/lib/db/types";
import type { Deps, Topic } from "@/lib/agents/types";
import { ollama, localTts } from "@/lib/providers/builtin";
import { isSafeUrl } from "@/lib/security/url";
import { canAutoUse } from "@/lib/compliance/license";

/** 既定は無料のローカル構成のみ。有料Providerは自動で使わない。 */
export async function defaultDeps(db: Db, genreSlug: string, env = process.env): Promise<Deps> {
  const videos = await db.list("videos"); const scripts = await db.list("scripts"); const items = await db.list("research_items");
  const llm = ollama(env.OLLAMA_HOST, env.OLLAMA_MODEL);
  if (!env.TTS_BIN || !env.TTS_MODEL) throw new Error("TTS_BIN / TTS_MODEL が未設定です（ローカルTTSの場所とモデルを設定してください）");
  const voice = localTts(env.TTS_BIN, env.TTS_MODEL, { license: env.TTS_MODEL_LICENSE ?? "要確認", commercialUse: (env.TTS_MODEL_COMMERCIAL as never) ?? "needs_review" });
  return {
    llm, voice, image: [], video: [], // AI画像/動画Providerは任意で追加（未設定→素材ライブラリ→モーション背景へフォールバック）
    history: { themes: items.map((i) => String(i.title)), scripts: scripts.map((s) => String(s.body)), structures: videos.map((v) => String(v.script_structure_id ?? "")).filter(Boolean) },
    fetchSources: async (genre) => {
      const g = (await db.list("genres")).find((x) => x.slug === genre);
      const srcs = (await db.list("content_sources")).filter((s) => s.genre_id === g?.id && s.enabled && s.url && isSafeUrl(String(s.url)));
      const out: Topic[] = [];
      for (const s of srcs) {
        const r = await fetch(String(s.url), { redirect: "error", signal: AbortSignal.timeout(15000) }).catch(() => null);
        if (!r?.ok) continue;
        const text = (await r.text()).replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<[^>]+>/g, " ").replace(/\s+/g, " ").slice(0, 20000);
        out.push({ title: String(s.name), summary: text.slice(0, 600), genre, meta: {}, sources: [{ url: String(s.url), name: String(s.name), author: String(s.author ?? ""), license: String(s.license ?? ""), licenseUrl: String(s.license_url ?? ""), text }] });
      }
      return out;
    },
    findAsset: async (category) => {
      const as = (await db.list("assets")).filter((a) => a.category === category || a.kind === "image" || a.kind === "video");
      const ls = await db.list("asset_licenses");
      for (const a of as) { const l = ls.find((x) => x.asset_id === a.id); const cu = String(l?.commercial_use ?? "needs_review") as never; if (canAutoUse(cu)) return { id: a.id, commercial_use: cu, path: String(a.file_path) }; }
      return null; // ライセンス不明は自動使用しない
    },
    render: async () => { throw new Error("render is injected by handler"); },
  };
}
