import { pickStructure, DEFAULT_GENRES } from "@/lib/genres";
import { clampDuration } from "@/lib/duration";
import type { Deps, Script, SceneDraft, Topic } from "./types";

const CHARS_PER_SEC = 6.5; // 日本語ナレーションの目安
export const targetChars = (sec: number) => Math.round(sec * CHARS_PER_SEC);

const SECTIONS = ["hook", "intro", "info", "development", "core", "analysis", "afterglow"] as const;

export const HEDGES = "未確認情報は断定せず「〜と言われています」「〜という説があります」を使う。ネット上で語られている話であることを必要に応じて明示する。";

export function buildPrompt(topic: Topic, genreName: string, structureId: string, sec: number, custom = ""): string {
  const src = topic.sources.map((s) => `- ${s.name} (${s.url})`).join("\n");
  return [
    `ジャンル: ${genreName} / 冒頭構成: ${structureId} / 目標尺: ${sec}秒(約${targetChars(sec)}文字)`,
    `構成: ${SECTIONS.join(" → ")}（冒頭は構成ID「${structureId}」に従う）`,
    `原文を引用・朗読せず、情報を整理し、自分の言葉で解説・考察を加えた独自台本にする。考察パートを全体の30%以上にする。`,
    HEDGES, custom,
    `テーマ: ${topic.title}\n要約: ${topic.summary}\n情報源:\n${src}`,
    `JSONで返す: {"scenes":[{"narration":"","sec":0,"visualPrompt":"","kind":"ai_image|stock|ai_video|motion","commentary":false}]}`,
  ].filter(Boolean).join("\n");
}

export async function writeScript(d: Deps, topic: Topic, genreSlug: string, durationSec: number, custom = ""): Promise<Script> {
  const g = DEFAULT_GENRES.find((x) => x.slug === genreSlug);
  const structureId = pickStructure(g?.structures ?? ["default"], d.history.structures);
  const sec = clampDuration(durationSec);
  const raw = await d.llm.complete(buildPrompt(topic, g?.name ?? genreSlug, structureId, sec, custom), { json: true });
  const parsed = JSON.parse(raw) as { scenes: (Omit<SceneDraft, "idx"> & { commentary?: boolean })[] };
  if (!parsed.scenes?.length) throw new Error("EMPTY_SCRIPT");
  const scenes: SceneDraft[] = parsed.scenes.map((s, i) => ({ idx: i, narration: s.narration, sec: s.sec, visualPrompt: s.visualPrompt, kind: s.kind }));
  const commentaryChars = parsed.scenes.filter((s) => s.commentary).reduce((n, s) => n + s.narration.length, 0);
  return { structureId, body: scenes.map((s) => s.narration).join("\n"), commentaryChars, scenes };
}
