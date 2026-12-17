import { randomBytes } from "node:crypto";
import { NextResponse } from "next/server";
import { deny, requireAdmin } from "@/lib/auth";

// video.upload = 受信箱への転送(下書き)。video.publish = 直接投稿(管理画面の投稿画面からワンクリック。審査前は自分だけ見られる投稿になる)。
export async function GET(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const u = new URL(req.url); const genre = u.searchParams.get("genre") ?? "";
  const state = randomBytes(24).toString("base64url"); const url = new URL("https://www.tiktok.com/v2/auth/authorize/");
  for (const [k, v] of Object.entries({ client_key: process.env.TIKTOK_CLIENT_KEY!, scope: "user.info.basic,video.upload,video.publish", response_type: "code", redirect_uri: `${u.origin}/api/oauth/tiktok/callback`, state })) url.searchParams.set(k, v);
  const res = NextResponse.redirect(url); res.cookies.set("oauth_t", `${state}.${genre}`, { httpOnly: true, secure: true, sameSite: "lax", path: "/api/oauth", maxAge: 600 }); return res;
}
