export const DURATIONS = [70, 90, 120, 150, 180] as const;
export const MIN_SEC = 70, MAX_SEC = 180;
export const clampDuration = (n: number) => Math.min(MAX_SEC, Math.max(MIN_SEC, Math.round(n)));
export const resolveDuration = (v: number | "auto", estimatedNarrationSec = 100) => (v === "auto" ? clampDuration(estimatedNarrationSec) : clampDuration(v));
