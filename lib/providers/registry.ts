import type { LLMProvider, VoiceProvider, ImageProvider, VideoProvider, StorageProvider, SocialProvider } from "./types";

type Kinds = { llm: LLMProvider; voice: VoiceProvider; image: ImageProvider; video: VideoProvider; storage: StorageProvider; social: SocialProvider };
const store: { [K in keyof Kinds]: Map<string, Kinds[K]> } = {
  llm: new Map(), voice: new Map(), image: new Map(), video: new Map(), storage: new Map(), social: new Map(),
};

export function register<K extends keyof Kinds>(kind: K, p: Kinds[K]) { (store[kind] as Map<string, Kinds[K]>).set(p.id, p); }

/**
 * 有料Providerへ勝手に切り替えない（仕様124-126）。
 * 候補のうち、無料 or ユーザーが明示許可した有料のみ。
 */
export function resolveChain<K extends "llm" | "voice" | "image" | "video">(
  kind: K, order: string[], allowPaid: string[] = [],
): Kinds[K][] {
  return order.map((id) => store[kind].get(id) as Kinds[K] | undefined)
    .filter((p): p is Kinds[K] => !!p && (!p.isPaid || allowPaid.includes(p.id)));
}

/** 失敗したら次へフォールバック。全滅時は最終フォールバックを呼ぶ。 */
export async function withFallback<T>(steps: Array<() => Promise<T>>, last: () => Promise<T>): Promise<{ value: T; usedIndex: number; errors: string[] }> {
  const errors: string[] = [];
  for (let i = 0; i < steps.length; i++) {
    try { return { value: await steps[i](), usedIndex: i, errors }; }
    catch (e) { errors.push(e instanceof Error ? e.message : String(e)); }
  }
  return { value: await last(), usedIndex: steps.length, errors };
}
