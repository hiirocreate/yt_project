import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
/** VOICEVOXの話者一覧の取得(GitHub Actions)を起動。 */
export async function POST() {
  const a = await requireAdmin(); if (!a) return deny();
  return (await dispatch("voice-speakers.yml")) ? Response.json({ ok: true }, { status: 202 }) : Response.json({ message: "起動できませんでした（GITHUB_DISPATCH_TOKEN を確認）" }, { status: 502 });
}
