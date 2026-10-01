import type { SocialProvider, PostInput } from "@/lib/providers/types";
import { call, type TokenSource } from "./http";

// 実装時点の公式仕様を要確認: https://developers.tiktok.com/doc/content-posting-api-reference-direct-post
const BASE = "https://open.tiktokapis.com/v2";
export const tiktokCreatorInfo = async (t: string) =>
  (await (await call(`${BASE}/post/publish/creator_info/query/`, { method: "POST", headers: { Authorization: `Bearer ${t}`, "Content-Type": "application/json; charset=UTF-8" } })).json()) as { data: { privacy_level_options: string[]; creator_nickname: string } };

export function tiktok(token: TokenSource, read: (p: string) => Promise<Uint8Array>): SocialProvider {
  return {
    id: "tiktok",
    async publish(accountId, i: PostInput) {
      const t = await token(accountId); const bytes = await read(i.videoPath);
      const size = bytes.length, chunk = Math.min(size, 64 * 1024 * 1024), total = Math.ceil(size / chunk);
      const init = await call(`${BASE}/post/publish/video/init/`, { method: "POST", headers: { Authorization: `Bearer ${t}`, "Content-Type": "application/json; charset=UTF-8" },
        body: JSON.stringify({ post_info: { title: `${i.title} ${i.hashtags.join(" ")}`.slice(0, 2200), privacy_level: i.visibility ?? "SELF_ONLY", is_aigc: i.isAigc },
          source_info: { source: "FILE_UPLOAD", video_size: size, chunk_size: chunk, total_chunk_count: total } }) });
      const { data: up } = (await init.json()) as { data: { publish_id: string; upload_url: string } };
      for (let n = 0; n < total; n++) {
        const s = n * chunk, e = Math.min(size, s + chunk) - 1;
        await call(up.upload_url, { method: "PUT", headers: { "Content-Type": "video/mp4", "Content-Range": `bytes ${s}-${e}/${size}` }, body: bytes.slice(s, e + 1) as BodyInit });
      }
      return { publishId: up.publish_id }; // post_id/post_url は status/fetch で後追い取得
    },
  };
}
