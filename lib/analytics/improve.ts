import type { VideoStat } from "./metrics";

export type Proposal = { id: string; axis: "duration" | "structure" | "postHour"; current: string; suggested: string; evidence: string; status: "proposed" | "adopted" | "rejected" };
const MIN_SAMPLES = 5;

function best<T extends string | number>(stats: VideoStat[], key: (s: VideoStat) => T) {
  const g = new Map<T, number[]>();
  stats.forEach((s) => g.set(key(s), [...(g.get(key(s)) ?? []), s.m.views]));
  return [...g].filter(([, v]) => v.length >= 2).map(([k, v]) => ({ k, n: v.length, avg: v.reduce((a, b) => a + b, 0) / v.length })).sort((a, b) => b.avg - a.avg)[0];
}

/** 傾向→改善案を生成。自動で設定は変更しない（仕様90）: 常に status=proposed。 */
export function propose(stats: VideoStat[], current: { duration: string; structure: string; postHour: string }): Proposal[] {
  if (stats.length < MIN_SAMPLES) return [];
  const out: Proposal[] = [];
  const add = (axis: Proposal["axis"], cur: string, b?: { k: string | number; n: number; avg: number }) => {
    if (b && String(b.k) !== cur) out.push({ id: `${axis}:${b.k}`, axis, current: cur, suggested: String(b.k), evidence: `${b.k}の平均再生数 ${Math.round(b.avg)}（${b.n}本）`, status: "proposed" });
  };
  add("duration", current.duration, best(stats, (s) => s.durationSec));
  add("structure", current.structure, best(stats, (s) => s.structureId));
  add("postHour", current.postHour, best(stats, (s) => s.postHour));
  return out;
}

/** 採用された提案のみ、新バージョンのプロンプト/設定として反映する（現在設定→提案→採用）。 */
export function adopt(p: Proposal): Proposal { return { ...p, status: "adopted" }; }
