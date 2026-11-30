"""FFmpegによる編集。シーンごとにクリップを作り(背景=動画/画像/モーション + 暗幕 + 解説カードのアニメーション)、
xfadeで繋ぎ、字幕(ASS)焼き込み、ナレーション+BGM(サイドチェーンダッキング)+効果音を合成、loudnormで音量を整える。
最終出力は 1080x1920 / 30fps / H.264 / AAC。720p素材はlanczosでアップスケール(画質向上は保証しない)。"""
from __future__ import annotations
import json, random, subprocess
from pathlib import Path
from . import cards

W, H, FPS = 1080, 1920, 30
XFADES = ["fade", "slideleft", "wipeup", "circleopen", "smoothleft", "fadeblack", "wiperight", "slideup"]

def run(cmd: list[str], what: str = "ffmpeg"):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: raise RuntimeError(f"{what} failed: {r.stderr[-600:]}")
    return r

def probe(path: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], "ffprobe")
    return json.loads(r.stdout)

def scene_clip(scene: dict, out: Path, work: Path, style: dict, extra: float, fps: int = FPS, w: int = W, h: int = H, hook: bool = False, card_y: float | None = None) -> Path:
    """scene: {dur, kind: video|image|motion, path, on_screen, idx}。extra=次シーンとの重なり秒。"""
    d = float(scene["dur"]) + extra; kind = scene.get("kind", "motion"); card = cards.overlay_card(scene.get("on_screen") or {}, style, work / f"card{scene['idx']}.png", hook=hook, y_frac=card_y)
    args = ["ffmpeg", "-y", "-v", "error"]; vf: str
    sw, sh = int(w * 1.08), int(h * 1.08)
    if kind == "video":
        args += ["-stream_loop", "-1", "-t", f"{d:.3f}", "-i", str(scene["path"])]
        vf = (f"[0:v]scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}:x='(in_w-{w})/2+sin(t/2.7)*{int(w*0.02)}':y='(in_h-{h})/2+cos(t/3.1)*{int(h*0.01)}',"
              f"setsar=1,fps={fps},unsharp=5:5:0.4:5:5:0.0,eq=saturation=1.08:contrast=1.03,setpts=PTS-STARTPTS[bg]")
    else:
        src = Path(scene["path"]) if kind == "image" else cards.motion_background(style.get("bg", ["#0b1020", "#1d2b64"]), style.get("accent", "#ffcc33"), work / f"bg{scene['idx']}.png", seed=scene["idx"])
        args += ["-loop", "1", "-framerate", str(fps), "-t", f"{d:.3f}", "-i", str(src)]
        n = int(d * fps) + 2; dirx = 1 if scene["idx"] % 2 == 0 else -1
        vf = (f"[0:v]scale={int(w*1.5)}:{int(h*1.5)}:force_original_aspect_ratio=increase:flags=lanczos,crop={int(w*1.5)}:{int(h*1.5)},"
              f"zoompan=z='min(1.0+0.0007*on,1.18)':x='iw/2-(iw/zoom/2)+{dirx}*on*0.15':y='ih/2-(ih/zoom/2)':d=1:s={w}x{h}:fps={fps},setsar=1,format=yuv420p[bg]")
    # 暗幕+ビネットで文字の可読性を確保
    vf += f";[bg]drawbox=x=0:y=0:w=iw:h=ih:color=black@0.30:t=fill,vignette=PI/5[dark]"
    if card:
        args += ["-loop", "1", "-framerate", str(fps), "-t", f"{d:.3f}", "-i", str(card)]
        # フェードイン+下からスライド、終了前にフェードアウト
        vf += (f";[1:v]format=rgba,fade=t=in:st=0.12:d=0.40:alpha=1,fade=t=out:st={max(d - extra - 0.30, 0.5):.2f}:d=0.28:alpha=1[ov]"
               f";[dark][ov]overlay=x=0:y='70*pow(1-min(t/0.55,1),3)':eval=frame:format=auto,format=yuv420p[v]")
    else:
        vf += ";[dark]format=yuv420p[v]"
    run(args + ["-filter_complex", vf, "-map", "[v]", "-an", "-t", f"{d:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-r", str(fps), "-pix_fmt", "yuv420p", str(out)], f"scene {scene['idx']}")
    return out

def pick_transitions(n: int, seed: int, template: str = "standard") -> list[str]:
    """単調な繰り返しを避けつつ、内容に合うテンプレートの範囲で遷移を選ぶ（連続同一は禁止）。"""
    pool = {"standard": XFADES, "calm": ["fade", "smoothleft", "fadeblack"], "punchy": ["slideleft", "wipeup", "circleopen", "slideup", "wiperight"]}.get(template, XFADES)
    r = random.Random(seed); out: list[str] = []
    for _ in range(max(n - 1, 0)):
        c = r.choice([t for t in pool if not out or t != out[-1]] or pool); out.append(c)
    return out

def assemble(clips: list[Path], durs: list[float], transitions: list[str], xf: float, ass: Path, narration: Path, out: Path,
             bgm: Path | None = None, bgm_volume: float = 0.14, sfx: Path | None = None, fontsdir: str | None = None, fps: int = FPS, crf: int = 18, preset: str = "medium", overlay=None):
    """clips[i]の長さ = durs[i] + xf(最後を除く)。xfadeのoffsetは累積durs。"""
    n = len(clips); args = ["ffmpeg", "-y", "-v", "error"]
    for c in clips: args += ["-i", str(c)]
    args += ["-i", str(narration)]; ai = n
    if bgm: args += ["-stream_loop", "-1", "-i", str(bgm)]
    if sfx: args += ["-i", str(sfx)]
    oi = None
    if overlay is not None and overlay.view:                       # キャラクタートラック(RGBAフレームをパイプで受け取る)
        vx, vy, vw, vh = overlay.view; oi = n + 1 + (1 if bgm else 0) + (1 if sfx else 0)
        args += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{vw}x{vh}", "-r", str(fps), "-i", "-"]
    f: list[str] = []
    if n == 1: f.append("[0:v]null[vx]")
    else:
        cum = 0.0; last = "0:v"
        for i in range(n - 1):
            cum += durs[i]; lab = f"x{i}"
            f.append(f"[{last}][{i + 1}:v]xfade=transition={transitions[i]}:duration={xf}:offset={cum:.3f}[{lab}]"); last = lab
        f.append(f"[{last}]null[vx]")
    fd = f":fontsdir={fontsdir}" if fontsdir else ""
    if oi is not None:
        f.append(f"[vx][{oi}:v]overlay=x={overlay.view[0]}:y={overlay.view[1]}:eof_action=pass:format=auto[vo]"); src = "vo"     # 字幕より下、映像・図解より上
    else: src = "vx"
    f.append(f"[{src}]ass='{str(ass).replace(chr(92), '/').replace(':', chr(92) + ':')}'{fd}[vout]")
    total = sum(durs); mix = [f"[{ai}:a]aresample=44100,aformat=channel_layouts=stereo,asplit=2[nar][narsc]"]
    labels = ["[nar]"]; idx = ai + 1
    if bgm:
        mix.append(f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={bgm_volume}[bg0]; [bg0][narsc]sidechaincompress=threshold=0.04:ratio=10:attack=15:release=400[bgd]"); labels.append("[bgd]"); idx += 1
    else: mix.append("[narsc]anullsink")
    if sfx and n > 1:
        cuts = []; cum = 0.0
        for i in range(n - 1): cum += durs[i]; cuts.append(max(int((cum - 0.1) * 1000), 0))
        mix.append(f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.35,asplit={len(cuts)}" + "".join(f"[s{i}]" for i in range(len(cuts))))
        for i, ms in enumerate(cuts): mix.append(f"[s{i}]adelay={ms}|{ms}[sd{i}]"); labels.append(f"[sd{i}]")
    mix.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0,alimiter=limit=0.95,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    args += ["-filter_complex", ";".join(f + [m.replace('; ', ';') for m in mix]), "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}",
             "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-r", str(fps), "-pix_fmt", "yuv420p", "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    if oi is not None:
        from .character.preview import pump
        pump(args, overlay.frames())
    else: run(args, "assemble")
    return out

def extract_frame(video: Path, t: float, dest: Path) -> Path:
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", str(dest)], "frame"); return dest
