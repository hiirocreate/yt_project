import type { Status } from "./license";
export type Checks = { originality: Status; license: Status; source: Status; ai: Status; platform: Status; template: Status };
export const DISCLAIMER = "このチェックはプラットフォームの収益化審査結果を保証するものではありません";

export function overall(c: Checks): Status {
  const v = Object.values(c);
  return v.includes("BLOCKED") ? "BLOCKED" : v.includes("WARNING") ? "WARNING" : "PASS";
}
export const sourceStatus = (n: number): Status => (n > 0 ? "PASS" : "BLOCKED");
/** AI生成素材を含むのにフラグ未設定ならWARNING。 */
export const aiStatus = (hasAi: boolean, flagged: boolean): Status => (hasAi && !flagged ? "BLOCKED" : "PASS");
/** 直近と同一構成ならWARNING（仕様61, 140）。 */
export const templateStatus = (current: string, recent: string[]): Status => (recent[recent.length - 1] === current ? "WARNING" : "PASS");

export type SelfCheck = { notVerbatim: boolean; noBulkCopy: boolean; ownStructure: boolean; ownNarration: boolean; ownEditing: boolean; variation: boolean; sourcesSaved: boolean; licensesOk: boolean; aiRecorded: boolean };
export const selfCheckPassed = (s: SelfCheck) => Object.values(s).every(Boolean);
