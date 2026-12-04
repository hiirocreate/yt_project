import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { dispatch, WORKFLOW_FOR } from "@/lib/github";
import { trashFiles } from "@/lib/drive";
import { randomUUID } from "node:crypto";

const Body = z.object({ action: z.enum(["regenerate", "rerender", "hold_publish", "cancel", "delete", "kick", "qc_override"]) });
/** 動画管理: 再生成(台本から) / 再編集(編集からやり直し・新バージョン) / 投稿保留。 */
export async function POST(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params; const b = Body.safeParse(await req.json().catch(() => null)); if (!b.success) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  const { data: p } = await a.sb.from("video_projects").select("id,status,version").eq("id", id).maybeSingle(); if (!p) return Response.json({ message: "見つかりません" }, { status: 404 });
  const tag = randomUUID().slice(0, 6);
  if (b.data.action === "hold_publish") {
    await a.sb.from("publishing_jobs").update({ status: "needs_human" }).eq("project_id", id).in("status", ["queued", "retry", "api_transfer_wait"]);
    await a.sb.from("video_jobs").update({ status: "CANCELLED" }).eq("project_id", id).in("kind", ["publish_youtube", "tiktok_upload"]).in("status", ["PENDING", "RETRYING"]); return Response.json({ ok: true });
  }
  if (b.data.action === "qc_override") {      // 品質検査の不合格を人が確認したうえで通す(記録を残す)
    const { data: cur } = await a.sb.from("video_projects").select("status,stage,final_drive_file_id").eq("id", id).single();
    if (!cur || cur.status !== "hold" || cur.stage !== "qc" || !cur.final_drive_file_id) return Response.json({ message: "品質検査で止まっている動画ではありません" }, { status: 409 });
    await a.sb.from("video_jobs").update({ status: "CANCELLED" }).eq("project_id", id).eq("kind", "qc").in("status", ["HOLD", "PENDING", "RETRYING"]);
    await a.sb.from("quality_reports").insert({ project_id: id, version: p.version, passed: true, checks: [{ name: "管理者による承認", passed: true, severity: "warning", detail: "品質検査の不合格を確認のうえ通過させました" }], summary: "管理者が手動で承認" });
    await a.sb.from("video_projects").update({ status: "upload", stage: "upload", hold_reason: null, hold_detail: null }).eq("id", id);
    await a.sb.from("video_jobs").insert({ kind: "drive_upload", project_id: id, payload: { override: true }, idempotency_key: `drive_upload:${id}:v${p.version}:o${tag}` });
    await dispatch("drive-upload.yml"); return Response.json({ ok: true });
  }
  if (b.data.action === "cancel") {      // 途中停止: 未着手の工程を取り消し、動画を「中止」にする（実行中の工程は完了後に止まる）
    await a.sb.from("video_jobs").update({ status: "CANCELLED" }).eq("project_id", id).in("status", ["PENDING", "RETRYING", "HOLD"]);
    await a.sb.from("publishing_jobs").update({ status: "needs_human" }).eq("project_id", id).in("status", ["queued", "retry", "api_transfer_wait"]);
    await a.sb.from("video_projects").update({ status: "cancelled", hold_reason: "管理画面から中止しました" }).eq("id", id); return Response.json({ ok: true });
  }
  if (b.data.action === "delete") {      // 削除: 投稿済みは不可（YouTube/TikTok側の動画は消えない）。Drive上のファイルは残る
    const { count } = await a.sb.from("publishing_jobs").select("id", { count: "exact", head: true }).eq("project_id", id).eq("status", "published");
    if (p.status === "published" || (count ?? 0) > 0) return Response.json({ message: "投稿済みの動画は削除できません（履歴保護）。" }, { status: 409 });
    await a.sb.from("video_jobs").update({ status: "CANCELLED" }).eq("project_id", id).in("status", ["PENDING", "RETRYING", "HOLD"]);
    const { data: pf } = await a.sb.from("video_projects").select("drive_folder_id").eq("id", id).single(); const { data: gf } = await a.sb.from("generated_files").select("drive_file_id").eq("project_id", id);
    await trashFiles([pf?.drive_folder_id, ...(gf ?? []).map((x) => x.drive_file_id)]);          // この動画のDriveのファイルもゴミ箱へ(共通素材は残す)
    const { error } = await a.sb.from("video_projects").delete().eq("id", id); if (error) return Response.json({ message: "削除できませんでした" }, { status: 500 }); return Response.json({ ok: true });
  }
  if (b.data.action === "kick") {        // 止まっている動画の処理を今すぐ起動する
    const { data: js } = await a.sb.from("video_jobs").select("kind,status").eq("project_id", id);
    if (p.status === "planned" && !(js ?? []).some((j) => ["PENDING", "RETRYING", "RUNNING"].includes(j.status))) {
      const { data: g } = await a.sb.from("video_projects").select("genre_id").eq("id", id).single();
      await a.sb.from("video_jobs").insert({ kind: "plan", project_id: id, payload: { genre_id: g?.genre_id }, idempotency_key: `plan:kick:${id}:${tag}` });
    }
    const { data: pend } = await a.sb.from("video_jobs").select("kind").eq("project_id", id).in("status", ["PENDING", "RETRYING"]);
    const wfs = [...new Set((pend ?? []).map((j) => WORKFLOW_FOR[j.kind]).filter(Boolean))]; const r = await Promise.all(wfs.map((w) => dispatch(w)));
    if (!wfs.length) return Response.json({ message: "起動する工程がありません" }, { status: 409 });
    if (r.some((x) => !x)) return Response.json({ message: "自動起動に失敗しました。VercelのGITHUB_DISPATCH_TOKEN・GITHUB_REPOSITORYと、GitHubのActionsが有効か確認してください。" }, { status: 502 });
    return Response.json({ ok: true });
  }
  if (["scripting", "assets", "voice", "render", "qc", "upload"].includes(p.status)) return Response.json({ message: "制作中のため、完了してから再実行してください" }, { status: 409 });
  const kind = b.data.action === "regenerate" ? "script" : "render"; const ver = p.version + 1;
  // キャラクター未出演の動画は、承認済みキャラ(ジャンルに割り当て済み)がいれば作り直し時に出演させる
  const { data: cur } = await a.sb.from("video_projects").select("genre_id,character_id").eq("id", id).single();
  if (cur && !cur.character_id) {
    const { data: ch } = await a.sb.from("characters").select("id,current_version_id").eq("status", "approved").is("archived_at", null).contains("genre_ids", [cur.genre_id]).not("current_version_id", "is", null).order("created_at").limit(1).maybeSingle();
    if (ch) await a.sb.from("video_projects").update({ character_id: ch.id, character_version_id: ch.current_version_id, character_fallback: null }).eq("id", id);
  }
  // やり直しの原因(確認待ちの理由・品質検査の不合格項目)を次の工程へ渡し、同じ失敗を繰り返さないようにする
  const { data: full } = await a.sb.from("video_projects").select("hold_reason,hold_detail,duration_sec,duration_target").eq("id", id).single();
  const { data: qr } = await a.sb.from("quality_reports").select("checks").eq("project_id", id).eq("passed", false).order("created_at", { ascending: false }).limit(1).maybeSingle();
  const fails = [...(((full?.hold_detail as any)?.failed ?? []) as { name: string; detail?: string }[]), ...((qr?.checks ?? []) as any[]).filter((c) => !c.passed).map((c) => ({ name: c.name, detail: c.detail }))];
  const uniq = [...new Map(fails.map((f) => [f.name, f])).values()];
  const feedback = [full?.hold_reason, ...uniq.map((f) => `${f.name}: ${f.detail ?? ""}`)].filter(Boolean).join(" / ").slice(0, 800);
  await a.sb.from("video_projects").update({ version: ver, status: kind === "script" ? "scripting" : "render", stage: kind === "script" ? "scripting" : "render", hold_reason: null, hold_detail: null }).eq("id", id);
  await a.sb.from("video_jobs").insert({ kind, project_id: id, payload: { manual: b.data.action, feedback, failed: uniq.map((f) => f.name), prev_duration: full?.duration_sec ?? null }, idempotency_key: `${kind}:${id}:v${ver}:m${tag}` });
  await dispatch(kind === "script" ? "script-generation.yml" : "video-rendering.yml"); return Response.json({ ok: true });
}
