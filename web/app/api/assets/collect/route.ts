import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
/** フリー素材(CC0のSE/BGM)の収集を開始(GitHub Actions)。 */
export async function POST() {
  const a = await requireAdmin(); if (!a) return deny();
  return (await dispatch("asset-library.yml")) ? Response.json({ ok: true }, { status: 202 }) : Response.json({ message: "起動できませんでした（GITHUB_DISPATCH_TOKEN を確認）" }, { status: 502 });
}
