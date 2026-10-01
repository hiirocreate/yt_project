/** 未監査クライアントのDirect Postは非公開(SELF_ONLY)のみ（仕様70）。 */
export function allowedPrivacy(audited: boolean, creatorOptions: string[]): string[] {
  return audited ? creatorOptions : creatorOptions.filter((o) => o === "SELF_ONLY");
}
export type TikTokConsent = { account: string; privacy: string; title: string; videoId: string; confirmedByUser: boolean };
export const canDirectPost = (c: TikTokConsent) => c.confirmedByUser && !!c.account && !!c.privacy && !!c.title;
