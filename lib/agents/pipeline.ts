import { checkOriginality } from "@/lib/compliance/originality";
import { research } from "./research";
import { writeScript } from "./script";
import { factCheck } from "./factcheck";
import { resolveScene } from "./scene";
import { complianceAgent } from "./compliance";
import type { Deps } from "./types";

export type PipelineInput = { genre: string; durationSec: number; customPrompt?: string; maxRewrites?: number };
export type Stage = "research" | "script" | "factcheck" | "originality" | "scene" | "voice" | "video" | "compliance";

/** Research→Script→FactCheck→Originality→Scene→Voice→Video→Compliance（仕様151）。Publishingは別ジョブ。 */
export async function runPipeline(d: Deps, inp: PipelineInput, save: (data: Uint8Array, mime: string) => Promise<string>, onStage: (s: Stage) => void = () => {}) {
  onStage("research");
  const { topic } = await research(d, inp.genre);

  let script, fact, orig, tries = 0;
  for (;;) {
    onStage("script"); script = await writeScript(d, topic, inp.genre, inp.durationSec, inp.customPrompt);
    onStage("factcheck"); fact = await factCheck(d, script, topic);
    onStage("originality");
    orig = checkOriginality({ script: script.body, sourceTexts: topic.sources.map((s) => s.text ?? ""), pastScripts: d.history.scripts, commentaryChars: script.commentaryChars });
    // 低独自性/ファクトチェック失敗は禁止ではなく再構成・再調査（仕様51, 136）
    if ((orig.action === "ok" && !fact.failed) || tries++ >= (inp.maxRewrites ?? 2)) break;
  }

  onStage("scene");
  const scenes = [];
  for (const s of script.scenes) scenes.push(await resolveScene(d, s, save));

  onStage("voice");
  const voice = await d.voice.synthesize(script.body, "default");
  const audioPath = await save(voice.audio, voice.mime);

  onStage("video");
  const out = await d.render({ scenes, audioPath, structureId: script.structureId });

  onStage("compliance");
  const aiFlag = scenes.some((s) => s.ai);
  const comp = complianceAgent({ topic, originality: orig, fact, scenes, aiFlag, structureId: script.structureId, recentStructures: d.history.structures, platformOk: true });
  return { topic, script, fact, originality: orig, scenes, audioPath, videoPath: out.path, containsAi: aiFlag, compliance: comp };
}
