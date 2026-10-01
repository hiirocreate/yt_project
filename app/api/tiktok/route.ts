import { NextResponse } from "next/server";
import { getDb } from "@/lib/db";
import { accountToken } from "@/lib/social/token";
import { tiktokCreatorInfo } from "@/lib/social/tiktok";
import { allowedPrivacy } from "@/lib/publish/tiktok";

/** TikTok投稿画面用: Creator情報(ニックネーム/選択可能な公開範囲)を取得。未審査は非公開のみ。 */
export async function GET(req: Request) {
  const id = new URL(req.url).searchParams.get("accountId") ?? ""; const db = getDb(); const a = await db.get("social_accounts", id);
  if (!a || a.platform !== "tiktok") return NextResponse.json({ error: "not_found" }, { status: 404 });
  try { const c = (await tiktokCreatorInfo(await accountToken(db, a as never))).data;
    return NextResponse.json({ nickname: c.creator_nickname, privacy: allowedPrivacy(a.api_audit_status === "audited", c.privacy_level_options), audited: a.api_audit_status === "audited" });
  } catch { return NextResponse.json({ error: "creator_info_failed" }, { status: 502 }); }
}
