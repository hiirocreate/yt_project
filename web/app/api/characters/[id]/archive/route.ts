import { deny, requireAdmin } from "@/lib/auth";
export async function POST(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params; const { data: c } = await a.sb.from("characters").select("archived_at,current_version_id").eq("id", id).maybeSingle(); if (!c) return Response.json({ message: "見つかりません" }, { status: 404 });
  const arch = !c.archived_at; await a.sb.from("characters").update({ archived_at: arch ? new Date().toISOString() : null, status: arch ? "archived" : c.current_version_id ? "approved" : "draft" }).eq("id", id); return Response.json({ ok: true });
}
