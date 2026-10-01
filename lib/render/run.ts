import { spawn } from "node:child_process";
import { mkdtemp, rm, writeFile, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { buildArgs, pickResolution, RES_720, type Visual } from "./ffmpeg";
import { allocate, splitLines, toAss, type Seg, type SubStyle } from "./subtitles";
import { parseWhisper, whisperArgs } from "./whisper";

export const exec = (cmd: string, args: string[]) => new Promise<void>((res, rej) => {
  const p = spawn(cmd, args, { stdio: ["ignore", "ignore", "pipe"] }); let err = "";
  p.stderr.on("data", (d) => (err = (err + d).slice(-2000)));
  p.on("error", rej); p.on("close", (c) => (c === 0 ? res() : rej(new Error(`${cmd} exit ${c}: ${err.split("\n").slice(-4).join(" ")}`))));
});

/** whisper.cpp でタイミング取得。失敗/未導入なら null（呼び出し側は文字数比配分へフォールバック）。 */
export async function whisperSegs(bin: string | undefined, model: string | undefined, wav: string, dir: string): Promise<Seg[] | null> {
  if (!bin || !model) return null;
  try { await exec(bin, whisperArgs(model, wav, join(dir, "w"))); return parseWhisper(JSON.parse(await readFile(join(dir, "w.json"), "utf8"))); } catch { return null; }
}

export type RenderInput = { scenes: { narration: string; sec: number; path: string | null; isVideo: boolean }[]; narrationPath: string; bgm?: string; sfx?: string; style: SubStyle; out: string; lowResource?: boolean; whisper?: { bin?: string; model?: string } };

/** 字幕生成→FFmpeg。1080pで失敗したら720pで再試行。一時ファイルは必ず削除。 */
export async function renderVideo(i: RenderInput): Promise<{ out: string; res: string }> {
  const dir = await mkdtemp(join(tmpdir(), "render-"));
  try {
    const timed = await whisperSegs(i.whisper?.bin, i.whisper?.model, i.narrationPath, dir);
    let t = 0; const segs: Seg[] = [];
    for (const s of i.scenes) { segs.push(...allocate(splitLines(s.narration), t, t + s.sec)); t += s.sec; }
    const ass = join(dir, "s.ass"); await writeFile(ass, toAss(timed?.length ? timed : segs, i.style, i.lowResource ? 720 : 1080, i.lowResource ? 1280 : 1920));
    const visuals: Visual[] = i.scenes.map((s) => ({ path: s.path, sec: s.sec, isVideo: s.isVideo }));
    const plan = { visuals, narration: i.narrationPath, bgm: i.bgm, sfx: i.sfx, assPath: ass, out: i.out };
    const first = pickResolution({ lowResource: i.lowResource });
    try { await exec("ffmpeg", buildArgs({ ...plan, res: first })); return { out: i.out, res: `${first.w}x${first.h}` }; }
    catch (e) { if (first === RES_720) throw e; await exec("ffmpeg", buildArgs({ ...plan, res: RES_720 })); return { out: i.out, res: "720x1280" }; }
  } finally { await rm(dir, { recursive: true, force: true }); }
}
