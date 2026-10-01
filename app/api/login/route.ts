import { NextResponse } from "next/server";
import { timingSafeEqual } from "node:crypto";
import { COOKIE, signSession } from "@/lib/auth";

export async function POST(req: Request) {
  const { password = "" } = (await req.json().catch(() => ({}))) as { password?: string };
  const want = Buffer.from(process.env.ADMIN_PASSWORD ?? ""), got = Buffer.from(String(password));
  if (!want.length || want.length !== got.length || !timingSafeEqual(want, got) || !process.env.SESSION_SECRET) return NextResponse.json({ error: "invalid" }, { status: 401 });
  const res = NextResponse.json({ ok: true });
  res.cookies.set(COOKIE, await signSession(process.env.SESSION_SECRET), { httpOnly: true, secure: true, sameSite: "strict", path: "/", maxAge: 7 * 86400 });
  return res;
}
