/** 処理を起動するため GitHub Actions の workflow_dispatch を呼ぶ(トークンはサーバーのみ)。失敗しても処理はcronで拾われる。 */
export async function dispatch(workflow: string, ref = "main"): Promise<boolean> {
  const tok = process.env.GITHUB_DISPATCH_TOKEN, repo = process.env.GITHUB_REPOSITORY; if (!tok || !repo) return false;
  const r = await fetch(`https://api.github.com/repos/${repo}/actions/workflows/${workflow}/dispatches`, { method: "POST", headers: { Authorization: `Bearer ${tok}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28" }, body: JSON.stringify({ ref }) });
  return r.status === 204;
}
export const WORKFLOW_FOR: Record<string, string> = { plan: "daily-planning.yml", script: "script-generation.yml", assets: "video-generation.yml", voice: "voice-generation.yml", render: "video-rendering.yml", compile: "video-rendering.yml", compile_request: "video-rendering.yml", qc: "quality-check.yml",
  drive_upload: "drive-upload.yml", publish_youtube: "publish-scheduler.yml", tiktok_upload: "publish-scheduler.yml", tiktok_status: "publish-scheduler.yml", yt_thumbnail: "publish-scheduler.yml", character_model: "character-model.yml", character_preview: "character-model.yml" };
