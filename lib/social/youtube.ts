import type { SocialProvider, PostInput } from "@/lib/providers/types";
import { call, type TokenSource } from "./http";

// 実装時点の公式仕様を要確認: https://developers.google.com/youtube/v3/docs/videos/insert
export function youtube(token: TokenSource, read: (path: string) => Promise<Uint8Array>): SocialProvider {
  return {
    id: "youtube",
    async publish(accountId, i: PostInput) {
      const t = await token(accountId);
      const meta = { snippet: { title: i.title.slice(0, 100), description: [i.description, ...i.hashtags].join("\n"), categoryId: "24" },
        status: { privacyStatus: i.visibility ?? "private", selfDeclaredMadeForKids: false, containsSyntheticMedia: i.isAigc } };
      const data = await read(i.videoPath);
      const init = await call("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", {
        method: "POST", headers: { Authorization: `Bearer ${t}`, "Content-Type": "application/json", "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": String(data.length) }, body: JSON.stringify(meta) });
      const up = init.headers.get("location"); if (!up) throw new Error("no upload url");
      const done = await call(up, { method: "PUT", headers: { "Content-Type": "video/mp4" }, body: data as BodyInit });
      const j = (await done.json()) as { id: string };
      return { publishId: j.id, postId: j.id, postUrl: `https://www.youtube.com/shorts/${j.id}` };
    },
  };
}
