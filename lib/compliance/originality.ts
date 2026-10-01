import type { Status } from "./license";

const grams = (s: string, n = 4) => {
  const t = s.replace(/\s+/g, "");
  const out = new Set<string>();
  for (let i = 0; i + n <= t.length; i++) out.add(t.slice(i, i + n));
  return out;
};
/** 文字n-gramのうち、比較元にも現れる割合（0-1）。 */
export function overlapRatio(script: string, reference: string): number {
  const a = grams(script); if (!a.size) return 0;
  const b = grams(reference); let hit = 0;
  for (const g of a) if (b.has(g)) hit++;
  return hit / a.size;
}

export type OriginalityInput = {
  script: string; sourceTexts: string[]; pastScripts: string[];
  commentaryChars: number; // 独自解説/考察パートの文字数
};
export type OriginalityResult = { score: number; status: Status; reasons: string[]; action: "ok" | "restructure" | "block" };

/** 内部品質スコア(0-100)。審査結果の予測ではない。低い場合は投稿禁止ではなく再構成。 */
export function checkOriginality(i: OriginalityInput): OriginalityResult {
  const reasons: string[] = [];
  const srcOverlap = Math.max(0, ...i.sourceTexts.map((t) => overlapRatio(i.script, t)));
  const pastOverlap = Math.max(0, ...i.pastScripts.map((t) => overlapRatio(i.script, t)));
  const commentary = Math.min(1, i.commentaryChars / Math.max(1, i.script.length) / 0.3);
  let score = 100 - srcOverlap * 70 - pastOverlap * 20 + (commentary - 1) * 10;
  score = Math.max(0, Math.min(100, Math.round(score)));
  if (srcOverlap >= 0.8) { reasons.push("原文をほぼそのまま使用しています"); return { score: Math.min(score, 10), status: "BLOCKED", reasons, action: "block" }; }
  if (srcOverlap >= 0.3) reasons.push("原文との表現の重なりが大きいため再構成が必要です");
  if (pastOverlap >= 0.5) reasons.push("過去動画と構成が非常に類似しています");
  if (commentary < 0.5) reasons.push("独自解説・考察の量が不足しています");
  const status: Status = srcOverlap >= 0.3 || score < 60 ? "WARNING" : pastOverlap >= 0.5 || commentary < 0.5 ? "WARNING" : "PASS";
  return { score, status, reasons, action: status === "PASS" ? "ok" : "restructure" };
}
