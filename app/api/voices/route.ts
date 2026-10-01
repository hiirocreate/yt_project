import { NextResponse } from "next/server";
import { z } from "zod";
import { getDb } from "@/lib/db";

/** Voice登録。UserVoiceは本人が権利を持つことの確認チェックが必須。商用可否が不明なら要確認。 */
export async function POST(req: Request) {
  const p = z.object({ name: z.string().min(1).max(40), provider: z.enum(["UserVoice", "LocalTTS", "FreeTTS", "ExternalTTS"]), model: z.string().max(100).optional(), voice: z.string().max(100).optional(),
    license: z.string().max(200).optional(), license_url: z.string().url().optional(), commercial_use: z.enum(["commercial_ok", "commercial_ng", "needs_review"]).default("needs_review"), rights: z.boolean().default(false) }).safeParse(await req.json().catch(() => null));
  if (!p.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  if (p.data.provider === "UserVoice" && !p.data.rights) return NextResponse.json({ error: "rights_required" }, { status: 422 });
  const { rights, ...d } = p.data; return NextResponse.json(await getDb().insert("voices", { ...d, user_owned_rights_confirmed: rights }), { status: 201 });
}
