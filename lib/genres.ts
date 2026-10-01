export type GenreSlug = "scp" | "backrooms" | "urban-legend" | "scary-thread";

export const DEFAULT_GENRES = [
  { slug: "scp", name: "SCP", subtitle_style: "clinical", structures: ["event-first", "anomaly-first", "mystery-first", "result-first"] },
  { slug: "backrooms", name: "Backrooms", subtitle_style: "eerie", structures: ["level-first", "entity-first", "mystery-first", "result-first"] },
  { slug: "urban-legend", name: "都市伝説", subtitle_style: "documentary", structures: ["rumor-first", "record-first", "question-first", "ending-first"] },
  { slug: "scary-thread", name: "怖いスレ", subtitle_style: "bbs", structures: ["scariest-res-first", "situation-first", "partial-ending-first", "odd-line-first"] },
] as const;

/** 同じ構成を連続使用しない（仕様140）。直近の履歴を避けて選ぶ。 */
export function pickStructure(structures: readonly string[], recent: string[], rnd: () => number = Math.random): string {
  const last = recent[recent.length - 1];
  const pool = structures.filter((s) => s !== last);
  const list = pool.length ? pool : structures;
  return list[Math.floor(rnd() * list.length)];
}
