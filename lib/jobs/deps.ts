import type { Db } from "@/lib/db/types";
import type { Deps, Topic } from "@/lib/agents/types";
import { ollama, localTts } from "@/lib/providers/builtin";
import { isSafeUrl } from "@/lib/security/url";
import { pollinations, httpImage, httpVideo } from "@/lib/providers/http";
import { overLimit } from "@/lib/usage";
import { canAutoUse } from "@/lib/compliance/license";

/** 既定は無料のローカル構成のみ。有料Providerは自動で使わない。 */
export async function defaultDeps(db: Db, genreSlug: string, env = process.env): Promise<Deps> {
  const videos = await db.list("videos"); const scripts = await db.list("scripts"); const items = await db.list("research_items");
  const llm = ollama(env.OLLAMA_HOST, env.OLLAMA_MODEL);
  if (!env.TTS_BIN || !env.TTS_MODEL) throw new Error("TTS_BIN / TTS_MODEL が未設定です（ローカルTTSの場所とモデルを設定してください）");
  const voice = localTts(env.TTS_BIN, env.TTS_MODEL, { license: env.TTS_MODEL_LICENSE ?? "要確認", commercialUse: (env.TTS_MODEL_COMMERCIAL as never) ?? "needs_review" });
  return {
    llm, voice, image: await imageProviders(db, env), video: await videoProviders(db, env), // 未設定/失敗/上限超過→素材ライブラリ→モーション背景へフォールバック
    history: { themes: items.map((i) => String(i.title)), scripts: scripts.map((s) => String(s.body)), structures: videos.map((v) => String(v.script_structure_id ?? "")).filter(Boolean) },
    fetchSources: async (genre) => {
      const g = (await db.list("genres")).find((x) => x.slug === genre);
      const srcs = (await db.list("content_sources")).filter((s) => s.genre_id === g?.id && s.enabled && s.url && isSafeUrl(String(s.url)));
      const out: Topic[] = [];
      for (const s of srcs) {
        const r = await fetch(String(s.url), { redirect: "error", signal: AbortSignal.timeout(15000) }).catch(() => null);
        if (!r?.ok) continue;
        const text = (await r.text()).replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<[^>]+>/g, " ").replace(/\s+/g, " ").slice(0, 20000);
        out.push({ title: String(s.name), summary: text.slice(0, 600), genre, meta: (s.meta as Record<string, string>) ?? {}, sources: [{ url: String(s.url), name: String(s.name), author: String(s.author ?? ""), license: String(s.license ?? ""), licenseUrl: String(s.license_url ?? ""), text }] });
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

const lic = (env: NodeJS.ProcessEnv, p: string) => ({ license: env[`${p}_LICENSE`] ?? "要確認", licenseUrl: env[`${p}_LICENSE_URL`], commercialUse: (env[`${p}_COMMERCIAL`] as never) ?? "needs_review" });
/** 画像Provider: 無料のみ既定。有料は ALLOW_PAID_PROVIDERS に明示したIDのみ。月間上限超過のProviderは除外。 */
async function imageProviders(db: Db, env: NodeJS.ProcessEnv) {
  const all = [] as import("@/lib/providers/types").ImageProvider[];
  if (env.IMAGE_FREE !== "off") all.push(pollinations(lic(env, "POLLINATIONS")));
  if (env.IMAGE_URL) all.push(httpImage("custom-image", env.IMAGE_URL, lic(env, "IMAGE"), env.IMAGE_PAID === "true"));
  const allow = (env.ALLOW_PAID_PROVIDERS ?? "").split(",");
  const out = []; for (const p of all) if ((!p.isPaid || allow.includes(p.id)) && !(await overLimit(db, p.id, "image"))) out.push(p); return out;
}
async function videoProviders(db: Db, env: NodeJS.ProcessEnv) {
  if (!env.VIDEO_URL) return [];
  const p = httpVideo("custom-video", env.VIDEO_URL, lic(env, "VIDEO"), env.VIDEO_PAID === "true");
  return (!p.isPaid || (env.ALLOW_PAID_PROVIDERS ?? "").split(",").includes(p.id)) && !(await overLimit(db, p.id, "video")) ? [p] : [];
}
