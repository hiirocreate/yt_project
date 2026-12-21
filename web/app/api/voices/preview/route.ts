import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
import { createHash, randomUUID } from "node:crypto";
import { LANGS, TTS_VOICES } from "@/lib/lang";

/** 外国語の声(Gemini TTS)の試聴: 作成済みならそのファイル、無ければ作成ジョブを投入(数十秒〜1分ほどで完成)。 */
const keyOf = (voice: string, lang: string, style: string) => `${voice}:${lang}:${createHash("sha1").update(style).digest("hex").slice(0, 8)}`;
async function lookup(sb: any, key: string): Promise<string | null> {
  const { data } = await sb.from("system_settings").select("value").eq("key", "tts_samples").maybeSingle(); return (data?.value as Record<string, { file_id?: string }> | undefined)?.[key]?.file_id ?? null;
}
export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny();
  const b = (await req.json().catch(() => ({}))) as { voice?: string; lang?: string; style?: string };
  const voice = TTS_VOICES.some(([k]) => k === b.voice) ? b.voice! : "Kore"; const lang = b.lang && b.lang !== "ja" && LANGS[b.lang] ? b.lang : "en"; const style = (b.style ?? "").trim().slice(0, 200);
  const key = keyOf(voice, lang, style); const file = await lookup(a.sb, key); if (file) return Response.json({ key, file_id: file });
  await a.sb.from("video_jobs").insert({ kind: "tts_preview", payload: { voice, lang, style, key }, max_attempts: 2, idempotency_key: `tts_preview:${key}:${randomUUID().slice(0, 6)}` });
  const ok = await dispatch("character-model.yml");
  return Response.json({ key, pending: true, message: ok ? "試聴を作成中です（1分ほど）" : "試聴を作成待ちです（自動処理で数分後に作られます）" }, { status: 202 });
}
export async function GET(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const key = new URL(req.url).searchParams.get("key") ?? "";
  const file = await lookup(a.sb, key); return Response.json({ key, file_id: file });
}
