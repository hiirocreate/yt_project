import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";

export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const p = z.object({ name: z.string().min(1).max(40), genre_ids: z.array(z.string().uuid()).max(10).default([]) }).safeParse(await req.json().catch(() => null));
  if (!p.success) return Response.json({ message: "名前を入力してください" }, { status: 400 });
  const { count } = await a.sb.from("characters").select("id", { head: true, count: "exact" }); const code = `Character_${String((count ?? 0) + 1).padStart(3, "0")}`;
  const { data, error } = await a.sb.from("characters").insert({ code, name: p.data.name, genre_ids: p.data.genre_ids }).select("id").single();
  if (error) return Response.json({ message: "登録できませんでした" }, { status: 500 }); return Response.json({ id: data.id }, { status: 201 });
}
