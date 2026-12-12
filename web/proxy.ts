import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

// 未ログインはログイン画面へ。/api/pull(署名付きURL)・/api/cron は独自認証のため除外。
const PUBLIC = ["/login", "/api/pull/", "/sw.js", "/manifest.webmanifest", "/icons/", "/offline.html", "/api/oauth/", "/privacy", "/terms", "/about", "/tiktokr1rGSQtPwYAswn3pa5ceatLEeU8jyOsr.txt", "/tiktokZ2UtucfoNMP1bohl0AVUDqo48fFN2z8A.txt"];   // 最後: TikTokのURL所有確認ファイル(このファイルだけ公開)
export async function proxy(req: NextRequest) {
  const p = req.nextUrl.pathname;
  if (PUBLIC.some((x) => p.startsWith(x))) return NextResponse.next();
  // CSRF: 状態変更APIは同一オリジンのみ
  if (!["GET", "HEAD"].includes(req.method)) { const o = req.headers.get("origin"); if (o && o !== req.nextUrl.origin) return new NextResponse("forbidden", { status: 403 }); }
  let res = NextResponse.next({ request: req });
  const sb = createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!, {
    cookies: { getAll: () => req.cookies.getAll(), setAll: (l) => { res = NextResponse.next({ request: req }); l.forEach(({ name, value, options }) => res.cookies.set(name, value, options)); } } });
  const { data: { user } } = await sb.auth.getUser();
  if (!user) return p.startsWith("/api/") ? NextResponse.json({ error: "unauthorized" }, { status: 401 }) : NextResponse.redirect(new URL("/login", req.url));
  return res;
}
export const config = { matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"] };
