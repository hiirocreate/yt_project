import { NextResponse, type NextRequest } from "next/server";
import { COOKIE, verifySession } from "@/lib/auth";

export async function middleware(req: NextRequest) {
  const secret = process.env.SESSION_SECRET;
  if (!secret || !process.env.ADMIN_PASSWORD) return NextResponse.next(); // 未設定のローカル開発時のみ認証スキップ
  const p = req.nextUrl.pathname;
  if (p.startsWith("/login") || p.startsWith("/api/login") || p.startsWith("/api/cron")) return NextResponse.next(); // cronは独自のBearer認証
  if (await verifySession(secret, req.cookies.get(COOKIE)?.value)) return NextResponse.next();
  return NextResponse.redirect(new URL("/login", req.url));
}
export const config = { matcher: ["/((?!_next|favicon.ico).*)"] };
