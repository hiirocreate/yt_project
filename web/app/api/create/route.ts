import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
import { randomUUID } from "node:crypto";

export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny();
  const p = z.object({ genre_ids: z.array(z.string().uuid()).min(1).max(10), count: z.number().int().min(1).max(5), format: z.enum(["short", "long", "compilation"]).default("short"), force: z.boolean().default(false) }).safeParse(await req.json().catch(() => null));
  if (!p.success) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  const { data: auto } = await a.sb.from("system_settings").select("value").eq("key", "automation").maybeSingle();
  if ((auto?.value as { paused?: boolean } | undefined)?.paused) return Response.json({ message: "自動処理が一時停止中です。設定から再開してください。" }, { status: 409 });
  const month = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 7);
  if (p.data.format === "compilation") {          // 総集編: その場で元動画を選んで作る(足りなければ作らない)
    const { data, error } = await a.sb.from("video_jobs").insert(p.data.genre_ids.map((g) => ({ kind: "compile_request", payload: { genre_id: g }, idempotency_key: `compile_req:${g}:${randomUUID()}` })));
    if (error) return Response.json({ message: "登録できませんでした" }, { status: 500 });
    const started = await dispatch("video-rendering.yml"); return Response.json({ queued: p.data.genre_ids.length, started, data }, { status: 202 });
  }
  if (p.data.format === "short" && !p.data.force) {        // 月の投稿数+予備(既定5本)まで作ったジャンルは止める。「異例で作る」(force)なら作れる
    const buf = Number((auto?.value as { monthly_buffer?: number } | undefined)?.monthly_buffer ?? 5);
    const { data: gs } = await a.sb.from("genres").select("id,name,monthly_target").in("id", p.data.genre_ids);
    const over: string[] = [];
    for (const g of gs ?? []) {
      const { count } = await a.sb.from("video_projects").select("id", { count: "exact", head: true }).eq("genre_id", g.id).eq("month", month).eq("format", "short").not("status", "in", "(cancelled,failed)");
      const t = Number(g.monthly_target ?? 0); const capN = t > 0 ? t + buf : 0;
      if ((count ?? 0) + p.data.count > capN) over.push(`${g.name}(${count ?? 0}/${capN}本)`);
    }
    if (over.length) return Response.json({ code: "cap", message: `今月の上限(投稿数+予備${buf}本)に達しています: ${over.join("、")}。それでも作る場合は「異例で作る」を押してください。` }, { status: 409 });
  }
  const pre = p.data.genre_ids.flatMap((g) => Array.from({ length: p.data.count }, () => ({ genre_id: g, month, status: "planned", stage: "planned", ...(p.data.format === "long" ? { format: "long", duration_target: 600 } : {}) })));
  const { data: projs, error: e1 } = await a.sb.from("video_projects").insert(pre).select("id,genre_id"); if (e1 || !projs) return Response.json({ message: "登録できませんでした" }, { status: 500 });
  const rows = projs.map((pr) => ({ kind: "plan", project_id: pr.id, payload: { genre_id: pr.genre_id, format: p.data.format }, idempotency_key: `plan:manual:${randomUUID()}` }));
  const { error } = await a.sb.from("video_jobs").insert(rows); if (error) return Response.json({ message: "登録できませんでした" }, { status: 500 });
  const started = await dispatch("daily-planning.yml"); return Response.json({ queued: rows.length, started }, { status: 202 });
}
