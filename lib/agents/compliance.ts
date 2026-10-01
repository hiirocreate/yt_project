import { licenseStatus } from "@/lib/compliance/license";
import { aiStatus, overall, sourceStatus, templateStatus, selfCheckPassed, type Checks, type SelfCheck } from "@/lib/compliance/overall";
import type { OriginalityResult } from "@/lib/compliance/originality";
import type { FactReport } from "./factcheck";
import type { ResolvedScene } from "./scene";
import type { Topic } from "./types";

export function complianceAgent(i: { topic: Topic; originality: OriginalityResult; fact: FactReport; scenes: ResolvedScene[]; aiFlag: boolean; structureId: string; recentStructures: string[]; platformOk: boolean }) {
  const assets = i.scenes.filter((s) => s.asset).map((s) => ({ commercial_use: s.asset!.commercial_use }));
  const hasAi = i.scenes.some((s) => s.ai);
  const checks: Checks = {
    originality: i.originality.status,
    license: licenseStatus(assets),
    source: i.fact.failed ? "BLOCKED" : sourceStatus(i.topic.sources.length),
    ai: aiStatus(hasAi, i.aiFlag),
    platform: i.platformOk ? "PASS" : "WARNING",
    template: templateStatus(i.structureId, i.recentStructures),
  };
  const self: SelfCheck = {
    notVerbatim: i.originality.action !== "block", noBulkCopy: i.originality.status !== "BLOCKED", ownStructure: !!i.structureId,
    ownNarration: true, ownEditing: i.scenes.length >= 3, variation: checks.template === "PASS", sourcesSaved: i.topic.sources.length > 0,
    licensesOk: checks.license === "PASS", aiRecorded: checks.ai === "PASS",
  };
  return { checks, overall: overall(checks), self, selfOk: selfCheckPassed(self), warnings: [...i.originality.reasons, ...i.fact.reasons] };
}
