export const CAPS = {
  youtube: { titleMax: 100, descMax: 5000, tagMax: 5, defaultTags: ["#shorts"] },
  tiktok: { titleMax: 150, descMax: 2200, tagMax: 5, defaultTags: ["#fyp"] },
  instagram: { titleMax: 125, descMax: 2200, tagMax: 10, defaultTags: ["#reels"] },
} as const;
export type Platform = keyof typeof CAPS;
