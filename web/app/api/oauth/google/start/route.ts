import { randomBytes } from "node:crypto";
import { NextResponse } from "next/server";
import { deny, requireAdmin } from "@/lib/auth";

// Drive: drive.file(このアプリが作成したファイルのみ)。YouTube: アップロード・チャンネル情報の参照・コメント返信/再生リスト/タイトル変更(force-ssl)・再生データ(Analytics)。
const SCOPES: Record<string, string> = { drive: "https://www.googleapis.com/auth/drive.file",
  youtube: "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly" };
export async function GET(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const u = new URL(req.url); const purpose = u.searchParams.get("purpose") ?? "drive"; const genre = u.searchParams.get("genre") ?? "";
  if (!SCOPES[purpose]) return Response.json({ error: "invalid" }, { status: 400 });
  const state = randomBytes(24).toString("base64url"); const redirect = `${u.origin}/api/oauth/google/callback`;
  const url = new URL("https://accounts.google.com/o/oauth2/v2/auth");
  for (const [k, v] of Object.entries({ client_id: process.env.GOOGLE_CLIENT_ID!, redirect_uri: redirect, response_type: "code", scope: SCOPES[purpose], access_type: "offline", prompt: "consent", include_granted_scopes: "false", state })) url.searchParams.set(k, v);
  const res = NextResponse.redirect(url); res.cookies.set("oauth_g", `${state}.${purpose}.${genre}`, { httpOnly: true, secure: true, sameSite: "lax", path: "/api/oauth", maxAge: 600 }); return res;
}
