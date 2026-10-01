import type { Db } from "@/lib/db/types";
/** 画面に出す通知（仕様82, 174）。重複通知は同じ未読メッセージなら作らない。 */
export async function notify(db: Db, kind: string, level: "info" | "warn" | "error", message: string, link = "") {
  const dup = (await db.list("notifications", { kind, message, read: false }))[0]; if (dup) return dup;
  return db.insert("notifications", { kind, level, message, link, read: false });
}
