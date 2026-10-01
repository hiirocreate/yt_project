// 特定サービスへハードコードしない。実装は registry に登録する。
export type LicenseInfo = { license: string; licenseUrl?: string; commercialUse: "commercial_ok" | "commercial_ng" | "needs_review" };
export type GenMeta = { provider: string; model: string; prompt: string; generatedAt: string; license: string };

export interface LLMProvider { id: string; isPaid: boolean; complete(prompt: string, opts?: { system?: string; json?: boolean }): Promise<string> }
export interface VoiceProvider { id: string; isPaid: boolean; license: LicenseInfo; synthesize(text: string, voice: string): Promise<{ audio: Uint8Array; mime: string }> }
export interface ImageProvider { id: string; isPaid: boolean; license: LicenseInfo; generate(prompt: string): Promise<{ data: Uint8Array; mime: string; meta: GenMeta }> }
export interface VideoProvider { id: string; isPaid: boolean; license: LicenseInfo; generate(prompt: string, sec: number): Promise<{ data: Uint8Array; mime: string; meta: GenMeta }> }
export interface StorageProvider { id: string; put(path: string, data: Uint8Array, mime: string): Promise<void>; get(path: string): Promise<Uint8Array>; remove(path: string): Promise<void> }

export type PostInput = { videoPath: string; title: string; description: string; hashtags: string[]; isAigc: boolean; visibility?: string; idempotencyKey: string };
export type PostResult = { publishId: string; postId?: string; postUrl?: string };
export interface SocialProvider {
  id: "youtube" | "tiktok" | "instagram";
  publish(accountId: string, input: PostInput): Promise<PostResult>;
}
