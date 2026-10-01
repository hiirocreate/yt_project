const JST = 9 * 3600_000;
/** 現在時刻以前で未予約の投稿枠(JST "HH:MM")を返す。同一日の枠は一度だけ。 */
export function dueSlots(now: Date, times: string[], alreadyScheduled: string[], maxPerDay: number): string[] {
  const local = new Date(now.getTime() + JST);
  const day = local.toISOString().slice(0, 10), cur = local.toISOString().slice(11, 16);
  const done = new Set(alreadyScheduled);
  return [...times].sort().filter((t) => t <= cur && !done.has(`${day}T${t}`)).slice(0, Math.max(0, maxPerDay - done.size)).map((t) => `${day}T${t}`);
}
