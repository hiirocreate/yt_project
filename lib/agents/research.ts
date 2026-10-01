import { overlapRatio } from "@/lib/compliance/originality";
import type { Deps, Topic } from "./types";

const DUP_THRESHOLD = 0.5;
/** 過去テーマと類似→duplicate（仕様46）。 */
export const isDuplicate = (title: string, past: string[]) => past.some((p) => overlapRatio(title, p) >= DUP_THRESHOLD);

/** 評価項目（仕様47）。各0-10。LLM評価を使えるが、失敗時はルールで代替。 */
export function scoreTopic(t: Topic, past: string[]): number {
  const s = t.scores ?? {};
  const info = s.info ?? Math.min(10, t.sources.length * 3 + (t.summary.length > 200 ? 3 : 0));
  const dup = isDuplicate(t.title, past) ? 10 : 0;
  const keys = ["info", "uniqueness", "story", "visualizable", "horror", "shortFit"];
  const vals = keys.map((k) => (k === "info" ? info : s[k] ?? 5));
  return vals.reduce((a, b) => a + b, 0) / keys.length - dup;
}

export async function research(d: Deps, genre: string): Promise<{ topic: Topic; rejected: Topic[] }> {
  const all = await d.fetchSources(genre);
  const rejected: Topic[] = [];
  const ok = all.filter((t) => {
    // 出典が無いネタは採用しない（仕様43, 60）
    if (!t.sources.length) { rejected.push(t); return false; }
    if (isDuplicate(t.title, d.history.themes)) { rejected.push(t); return false; }
    return true;
  });
  if (!ok.length) throw new Error("NO_TOPIC");
  ok.sort((a, b) => scoreTopic(b, d.history.themes) - scoreTopic(a, d.history.themes));
  return { topic: ok[0], rejected };
}
