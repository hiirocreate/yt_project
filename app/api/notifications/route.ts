import { NextResponse } from "next/server";
import { getDb } from "@/lib/db";
export async function PATCH(req: Request) { const id = new URL(req.url).searchParams.get("id"); if (!id) return NextResponse.json({ error: "invalid" }, { status: 400 }); await getDb().update("notifications", id, { read: true }); return NextResponse.json({ ok: true }); }
