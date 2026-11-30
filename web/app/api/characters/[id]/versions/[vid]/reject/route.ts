import { deny, requireAdmin } from "@/lib/auth";
export async function POST(_: Request, { params }: { params: Promise<{ id: string; vid: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id, vid } = await params;
  await a.sb.from("character_versions").update({ status: "rejected" }).eq("id", vid).eq("character_id", id).eq("status", "review");
  const { data: c } = await a.sb.from("characters").select("current_version_id").eq("id", id).maybeSingle(); if (!c?.current_version_id) await a.sb.from("characters").update({ status: "draft" }).eq("id", id); return Response.json({ ok: true });
}
