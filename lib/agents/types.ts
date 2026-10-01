import type { LLMProvider, VoiceProvider, ImageProvider, VideoProvider } from "@/lib/providers/types";
import type { Commercial } from "@/lib/compliance/license";

export type FactClass = "FACT" | "UNCONFIRMED" | "RUMOR" | "FICTION";
export type SourceRef = { url: string; name: string; author?: string; license?: string; licenseUrl?: string; text?: string };
export type Topic = { title: string; summary: string; genre: string; sources: SourceRef[]; meta: Record<string, string>; scores?: Record<string, number> };
export type Claim = { text: string; cls: FactClass; sourceUrl?: string };
export type SceneDraft = { idx: number; narration: string; sec: number; visualPrompt: string; kind: "ai_video" | "ai_image" | "stock" | "user" | "motion"; claims?: Claim[] };
export type AssetUse = { id: string; commercial_use: Commercial; ai?: { provider: string; model: string; prompt: string; generatedAt: string }; path: string };
export type Script = { structureId: string; body: string; commentaryChars: number; scenes: SceneDraft[] };

export type Deps = {
  llm: LLMProvider; voice: VoiceProvider; image: ImageProvider[]; video: VideoProvider[];
  /** 過去に使ったテーマ/台本/構成（重複・テンプレ防止用） */
  history: { themes: string[]; scripts: string[]; structures: string[] };
  /** ジャンル別の候補ソースを取得（SSRF検証済URLのみ） */
  fetchSources: (genre: string) => Promise<Topic[]>;
  /** 素材ライブラリから商用OKのみ返す */
  findAsset: (category: string) => Promise<AssetUse | null>;
  render: (plan: unknown) => Promise<{ path: string }>;
  now?: () => Date;
};
