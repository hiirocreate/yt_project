export type Visual = { path: string | null; sec: number; isVideo: boolean }; // path=null → モーション背景
export type Res = { w: number; h: number };
export const RES_1080: Res = { w: 1080, h: 1920 };
export const RES_720: Res = { w: 720, h: 1280 };

/** 処理環境に応じて720pへフォールバック（仕様19）。 */
export const pickResolution = (opts: { lowResource?: boolean }) => (opts.lowResource ? RES_720 : RES_1080);

export type RenderPlan = { visuals: Visual[]; narration: string; bgm?: string; assPath: string; out: string; res?: Res; fps?: number; bgmVolume?: number; sfx?: string };

/** FFmpeg引数を組み立てる（9:16 / H.264 / MP4）。 */
export function buildArgs(p: RenderPlan): string[] {
  const { w, h } = p.res ?? RES_1080, fps = p.fps ?? 30;
  const args: string[] = ["-y"];
  p.visuals.forEach((v) => {
    if (!v.path) args.push("-f", "lavfi", "-t", String(v.sec), "-i", `gradients=s=${w}x${h}:d=${v.sec}:r=${fps}:speed=0.02`);
    else if (v.isVideo) args.push("-t", String(v.sec), "-i", v.path);
    else args.push("-loop", "1", "-framerate", String(fps), "-t", String(v.sec), "-i", v.path);
  });
  const n = p.visuals.length;
  args.push("-i", p.narration); const aIdx = n;
  if (p.bgm) args.push("-stream_loop", "-1", "-i", p.bgm);
  const sIdx = aIdx + 1 + (p.bgm ? 1 : 0); if (p.sfx) args.push("-i", p.sfx);
  const f = p.visuals.map((_, i) => `[${i}:v]scale=${w}:${h}:force_original_aspect_ratio=increase,crop=${w}:${h},setsar=1,fps=${fps},format=yuv420p[v${i}]`);
  f.push(`${p.visuals.map((_, i) => `[v${i}]`).join("")}concat=n=${n}:v=1:a=0[cat]`);
  f.push(`[cat]ass=${p.assPath.replace(/[\\:']/g, "\\$&")}[vout]`);
  const mix = [`[${aIdx}:a]`]; if (p.bgm) { f.push(`[${aIdx + 1}:a]volume=${p.bgmVolume ?? 0.12}[bg]`); mix.push("[bg]"); } if (p.sfx) { f.push(`[${sIdx}:a]volume=0.5[fx]`); mix.push("[fx]"); }
  f.push(mix.length > 1 ? `${mix.join("")}amix=inputs=${mix.length}:duration=first:dropout_transition=0[aout]` : `[${aIdx}:a]anull[aout]`);
  args.push("-filter_complex", f.join(";"), "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", p.out);
  return args;
}
