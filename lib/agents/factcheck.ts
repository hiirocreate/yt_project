import type { Claim, Deps, Script, Topic } from "./types";

export type FactReport = { claims: Claim[]; failed: boolean; reasons: string[] };

/** 主張を FACT/UNCONFIRMED/RUMOR/FICTION に分類。出典のないFACTは捏造扱い（仕様133,136）。 */
export async function factCheck(d: Deps, script: Script, topic: Topic): Promise<FactReport> {
  const raw = await d.llm.complete(
    `次の台本の主張を抽出し FACT/UNCONFIRMED/RUMOR/FICTION に分類。FACTには情報源URLを付与。JSON: {"claims":[{"text":"","cls":"","sourceUrl":""}]}\n情報源: ${topic.sources.map((s) => s.url).join(", ")}\n台本:\n${script.body}`,
    { json: true });
  const claims = (JSON.parse(raw).claims ?? []) as Claim[];
  return verifyClaims(claims, topic.sources.map((s) => s.url));
}

export function verifyClaims(claims: Claim[], knownUrls: string[]): FactReport {
  const reasons: string[] = [];
  for (const c of claims) {
    if (c.cls === "FACT" && (!c.sourceUrl || !knownUrls.includes(c.sourceUrl))) reasons.push(`出典のない事実主張: ${c.text}`);
  }
  return { claims, failed: reasons.length > 0, reasons }; // failed → "FACT CHECK FAILED" として再調査
}

/** 断定を避ける言い換え。UNCONFIRMED/RUMORの文末が断定形なら要修正。 */
export const needsHedge = (c: Claim) => (c.cls === "UNCONFIRMED" || c.cls === "RUMOR") && !/(と言われ|という説|とされ|語られ|噂)/.test(c.text);
