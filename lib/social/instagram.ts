import type { SocialProvider, PostInput } from "@/lib/providers/types";
import { call, type TokenSource } from "./http";

// 実装時点の公式仕様を要確認: https://developers.facebook.com/docs/instagram-platform/content-publishing
// Reelsは公開URL(video_url)が必要。signedUrl は短寿命URLを返す（SSRF/漏洩に注意）。
export function instagram(token: TokenSource, signedUrl: (path: string) => Promise<string>): SocialProvider {
  const G = "https://graph.facebook.com/v21.0";
  return {
    id: "instagram",
    async publish(igUserId, i: PostInput) {
      const t = await token(igUserId);
      const caption = [i.description, ...i.hashtags].join("\n");
      const c = (await (await call(`${G}/${igUserId}/media`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ media_type: "REELS", video_url: await signedUrl(i.videoPath), caption, access_token: t }) })).json()) as { id: string };
      const p = (await (await call(`${G}/${igUserId}/media_publish`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ creation_id: c.id, access_token: t }) })).json()) as { id: string };
      const link = await (await call(`${G}/${p.id}?fields=permalink&access_token=${encodeURIComponent(t)}`, { method: "GET" })).json().catch(() => ({})) as { permalink?: string };
      return { publishId: c.id, postId: p.id, postUrl: link.permalink };
    },
  };
}
