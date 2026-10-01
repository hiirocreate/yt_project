import type { ImageProvider, VideoProvider, LicenseInfo, GenMeta } from "./types";

const meta = (id: string, model: string, prompt: string, license: string): GenMeta => ({ provider: id, model, prompt, generatedAt: new Date().toISOString(), license });
async function getBytes(url: string, timeout = 120_000) {
  const r = await fetch(url, { signal: AbortSignal.timeout(timeout) }); if (!r.ok) throw new Error(`http ${r.status}`);
  return { data: new Uint8Array(await r.arrayBuffer()), mime: r.headers.get("content-type")?.split(";")[0] ?? "application/octet-stream" };
}
/** 無料・キー不要の画像生成（Pollinations）。商用可否は利用者が規約を確認して license に指定する（既定=要確認→自動使用されない）。 */
export const pollinations = (license: LicenseInfo = { license: "Pollinations terms", licenseUrl: "https://pollinations.ai", commercialUse: "needs_review" }, model = "flux"): ImageProvider => ({
  id: "pollinations", isPaid: false, license,
  async generate(prompt) {
    const r = await getBytes(`https://image.pollinations.ai/prompt/${encodeURIComponent(prompt)}?width=1080&height=1920&nologo=true&model=${model}`);
    if (!r.mime.startsWith("image/")) throw new Error("not image");
    return { ...r, meta: meta("pollinations", model, prompt, license.license) };
  },
});
/** 任意のHTTPエンドポイント(URLテンプレートに {prompt} {sec})。ローカルComfyUIラッパー/他サービス用。 */
export const httpImage = (id: string, template: string, license: LicenseInfo, isPaid = false): ImageProvider => ({
  id, isPaid, license, async generate(prompt) { const r = await getBytes(template.replace("{prompt}", encodeURIComponent(prompt))); return { ...r, meta: meta(id, id, prompt, license.license) }; },
});
export const httpVideo = (id: string, template: string, license: LicenseInfo, isPaid = false): VideoProvider => ({
  id, isPaid, license, async generate(prompt, sec) { const r = await getBytes(template.replace("{prompt}", encodeURIComponent(prompt)).replace("{sec}", String(sec)), 600_000); if (!r.mime.startsWith("video/")) throw new Error("not video"); return { ...r, meta: meta(id, id, prompt, license.license) }; },
});
