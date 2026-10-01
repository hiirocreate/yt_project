import { withFallback } from "@/lib/providers/registry";
import type { AssetUse, Deps, SceneDraft } from "./types";

export type ResolvedScene = SceneDraft & { asset: AssetUse | null; used: SceneDraft["kind"]; ai?: AssetUse["ai"]; errors: string[] };

/** AI動画→AI画像→フリー→ユーザー素材→モーション背景（仕様22）。動画全体は失敗させない。 */
export async function resolveScene(d: Deps, s: SceneDraft, save: (data: Uint8Array, mime: string) => Promise<string>): Promise<ResolvedScene> {
  const steps: Array<() => Promise<{ asset: AssetUse; used: SceneDraft["kind"] }>> = [];
  if (s.kind === "ai_video") for (const p of d.video) steps.push(async () => {
    const r = await p.generate(s.visualPrompt, s.sec);
    return { used: "ai_video", asset: { id: crypto.randomUUID(), commercial_use: p.license.commercialUse, path: await save(r.data, r.mime), ai: { provider: r.meta.provider, model: r.meta.model, prompt: r.meta.prompt, generatedAt: r.meta.generatedAt } } };
  });
  if (s.kind === "ai_video" || s.kind === "ai_image") for (const p of d.image) steps.push(async () => {
    const r = await p.generate(s.visualPrompt);
    return { used: "ai_image", asset: { id: crypto.randomUUID(), commercial_use: p.license.commercialUse, path: await save(r.data, r.mime), ai: { provider: r.meta.provider, model: r.meta.model, prompt: r.meta.prompt, generatedAt: r.meta.generatedAt } } };
  });
  for (const kind of ["stock", "user"] as const) steps.push(async () => {
    const a = await d.findAsset(s.visualPrompt);
    if (!a) throw new Error(`no ${kind} asset`);
    return { used: kind, asset: a };
  });
  const r = await withFallback(steps, async () => ({ used: "motion" as const, asset: null as unknown as AssetUse }));
  return { ...s, asset: r.value.asset ?? null, used: r.value.used, ai: r.value.asset?.ai, errors: r.errors };
}
