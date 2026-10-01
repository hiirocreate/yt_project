export type Commercial = "commercial_ok" | "commercial_ng" | "needs_review";
export type Status = "PASS" | "WARNING" | "BLOCKED";

export const LICENSE_WARNING = "⚠ この素材は商用利用条件を確認してください";

/** ライセンス不明/不可は自動使用禁止（仕様37, 29）。 */
export function canAutoUse(c: Commercial): boolean { return c === "commercial_ok"; }

export function licenseStatus(items: { commercial_use: Commercial }[]): Status {
  if (items.some((i) => i.commercial_use === "commercial_ng")) return "BLOCKED";
  if (items.some((i) => i.commercial_use === "needs_review")) return "BLOCKED";
  return "PASS";
}

/** 自分の声は本人が権利確認済みのもののみ。 */
export function canAutoSelectVoice(v: { provider: string; commercial_use: Commercial; user_owned_rights_confirmed?: boolean }): boolean {
  if (v.provider === "UserVoice" && !v.user_owned_rights_confirmed) return false;
  return canAutoUse(v.commercial_use);
}
