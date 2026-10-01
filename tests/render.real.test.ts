import { describe, it, expect } from "vitest";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { renderVideo } from "@/lib/render/run";

const has = spawnSync("ffmpeg", ["-version"]).status === 0;
describe.skipIf(!has)("real ffmpeg render", () => {
  it("renders 9:16 H.264 mp4 with motion background + subtitles", async () => {
    const d = mkdtempSync(join(tmpdir(), "rt-")); const wav = join(d, "n.wav"), out = join(d, "o.mp4"), img = join(d, "a.png");
    execFileSync("ffmpeg", ["-y", "-f", "lavfi", "-i", "sine=frequency=300:duration=6", wav], { stdio: "ignore" });
    execFileSync("ffmpeg", ["-y", "-f", "lavfi", "-i", "color=c=red:s=640x360", "-frames:v", "1", img], { stdio: "ignore" });
    const r = await renderVideo({ scenes: [{ narration: "これはテストの字幕です、短く分割されます。", sec: 3, path: img, isVideo: false }, { narration: "二つ目のシーン。", sec: 3, path: null, isVideo: false }], narrationPath: wav, bgm: wav, sfx: wav, style: "plain", out, lowResource: true });
    expect(existsSync(out)).toBe(true);
    const p = JSON.parse(execFileSync("ffprobe", ["-v", "error", "-show_streams", "-of", "json", out]).toString());
    const v = p.streams.find((s: any) => s.codec_type === "video");
    expect(v.codec_name).toBe("h264"); expect(v.width / v.height).toBeCloseTo(9 / 16, 2); expect(r.res).toBe("720x1280");
  }, 60_000);
});
