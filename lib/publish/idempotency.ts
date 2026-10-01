import { createHash } from "node:crypto";
/** platform+account+video 単位（仕様83, 177）。 */
export const idempotencyKey = (platform: string, accountId: string, videoId: string) =>
  createHash("sha256").update(`${platform}:${accountId}:${videoId}`).digest("hex");
