"""FFmpegによる編集。シーンごとにクリップを作り(背景=動画/画像/モーション + 暗幕 + 解説カードのアニメーション)、
xfadeで繋ぎ、字幕(ASS)焼き込み、ナレーション+BGM(サイドチェーンダッキング)+効果音を合成、loudnormで音量を整える。
最終出力は 1080x1920 / 30fps / H.264 / AAC。720p素材はlanczosでアップスケール(画質向上は保証しない)。"""
from __future__ import annotations
import json, random, subprocess
from pathlib import Path
from . import cards

W, H, FPS = 1080, 1920, 30
XFADES = ["fade", "smoothleft", "smoothup", "fade", "smoothright", "zoomin"]       # 短尺向けに控えめで自然な遷移のみ

def run(cmd: list[str], what: str = "ffmpeg"):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: raise RuntimeError(f"{what} failed: {r.stderr[-600:]}")
    return r

def probe(path: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], "ffprobe")
    return json.loads(r.stdout)

def scene_clip(scene: dict, out: Path, work: Path, style: dict, extra: float, fps: int = FPS, w: int | None = None, h: int | None = None, hook: bool = False, card_y: float | None = None) -> Path:
    """scene: {dur, kind: video|image|motion, path, on_screen, idx}。extra=次シーンとの重なり秒。"""
    w, h = w or W, h or H
    d = float(scene["dur"]) + extra; kind = scene.get("kind", "motion")
    card = scene.get("card_path") or cards.overlay_card(scene.get("on_screen") or {}, style, work / f"card{scene['idx']}.png", hook=hook, y_frac=card_y)
    args = ["ffmpeg", "-y", "-v", "error"]; vf: str
    sw, sh = int(w * 1.08), int(h * 1.08)
    if kind == "video":
        args += ["-stream_loop", "-1", "-t", f"{d:.3f}", "-i", str(scene["path"])]
        vf = (f"[0:v]scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}:x='(in_w-{w})/2+sin(t/2.7)*{int(w*0.02)}':y='(in_h-{h})/2+cos(t/3.1)*{int(h*0.01)}',"
              f"setsar=1,fps={fps},unsharp=5:5:0.4:5:5:0.0,eq=saturation=1.08:contrast=1.03,setpts=PTS-STARTPTS[bg]")
    elif scene.get("simple"):                        # シンプルな静止背景(まとめ風)
        src = cards.simple_background(style.get("thread_bg") or style.get("bg", ["#14161c", "#22262f"]), work / "bg_simple.png")
        args += ["-loop", "1", "-framerate", str(fps), "-t", f"{d:.3f}", "-i", str(src)]
        vf = f"[0:v]scale={w}:{h},setsar=1,fps={fps},format=yuv420p[bg]"
    else:
        src = Path(scene["path"]) if kind == "image" else cards.motion_background(style.get("bg", ["#0b1020", "#1d2b64"]), style.get("accent", "#ffcc33"), work / f"bg{scene.get('bg_seed', scene['idx'])}.png", seed=scene.get("bg_seed", scene["idx"]))
        args += ["-loop", "1", "-framerate", str(fps), "-t", f"{d:.3f}", "-i", str(src)]
        n = int(d * fps) + 2; dirx = 1 if scene["idx"] % 2 == 0 else -1
        vf = (f"[0:v]scale={int(w*1.5)}:{int(h*1.5)}:force_original_aspect_ratio=increase:flags=lanczos,crop={int(w*1.5)}:{int(h*1.5)},"
              f"zoompan=z='min(1.0+0.0007*on,1.18)':x='iw/2-(iw/zoom/2)+{dirx}*on*0.15':y='ih/2-(ih/zoom/2)':d=1:s={w}x{h}:fps={fps},setsar=1,format=yuv420p[bg]")
    # 暗幕+ビネットで文字の可読性を確保
    vf += f";[bg]drawbox=x=0:y=0:w=iw:h=ih:color=black@0.30:t=fill,vignette=PI/5[dark]"
    if card:
        args += ["-loop", "1", "-framerate", str(fps), "-t", f"{d:.3f}", "-i", str(card)]
        # フェードイン+下からスライド、終了前にフェードアウト
        if scene.get("card_anim") == "none":          # まとめ風: レスはパッと表示(ページはそのまま積み上がる)
            vf += ";[1:v]format=rgba[ov];[dark][ov]overlay=x=0:y=0:format=auto,format=yuv420p[v]"
        else:
            vf += (f";[1:v]format=rgba,fade=t=in:st=0.12:d=0.40:alpha=1,fade=t=out:st={max(d - extra - 0.30, 0.5):.2f}:d=0.28:alpha=1[ov]"
                   f";[dark][ov]overlay=x=0:y='70*pow(1-min(t/0.55,1),3)':eval=frame:format=auto,format=yuv420p[v]")
    else:
        vf += ";[dark]format=yuv420p[v]"
    run(args + ["-filter_complex", vf, "-map", "[v]", "-an", "-t", f"{d:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-r", str(fps), "-pix_fmt", "yuv420p", str(out)], f"scene {scene['idx']}")
    return out

def pick_transitions(n: int, seed: int, template: str = "standard") -> list[str]:
    """単調な繰り返しを避けつつ、内容に合うテンプレートの範囲で遷移を選ぶ（連続同一は禁止）。"""
    pool = {"standard": XFADES, "calm": ["fade", "smoothleft", "fade"], "punchy": ["smoothleft", "smoothup", "zoomin", "smoothright"]}.get(template, XFADES)
    r = random.Random(seed); out: list[str] = []
    for _ in range(max(n - 1, 0)):
        c = r.choice([t for t in pool if not out or t != out[-1]] or pool); out.append(c)
    return out

CHUNK = 20

def _prerender(clips: list[Path], durs: list[float], transitions: list[str], xf: float, dest: Path, fps: int) -> Path:
    """クリップを20本ずつ場面転換(xfade)つきでつなぎ、最後に1本へ連結する(映像だけ)。かたまりの境目は切り替え(長さは台本どおり)。"""
    parts = []; n = len(clips)
    for c, a in enumerate(range(0, n, CHUNK)):
        b = min(a + CHUNK, n); seg = dest.with_name(f"{dest.stem}_{c:03d}.mp4"); args = ["ffmpeg", "-y", "-v", "error"]
        for p in clips[a:b]: args += ["-i", str(p)]
        f: list[str] = []; last = "0:v"; cum = 0.0
        for i in range(a, b - 1):
            cum += durs[i]; lab = f"x{i}"; f.append(f"[{last}][{i - a + 1}:v]xfade=transition={transitions[i]}:duration={xf}:offset={cum:.3f}[{lab}]"); last = lab
        f.append(f"[{last}]null[v]")
        args += ["-filter_complex", ";".join(f), "-map", "[v]", "-t", f"{sum(durs[a:b]):.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-r", str(fps), "-pix_fmt", "yuv420p", str(seg)]
        run(args, "prerender"); parts.append(seg)
    lst = dest.with_suffix(".txt"); lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(dest)], "concat")
    for p in parts: p.unlink(missing_ok=True)
    return dest

def assemble(clips: list[Path], durs: list[float], transitions: list[str], xf: float, ass: Path, narration: Path, out: Path,
             bgm: Path | None = None, bgm_volume: float = 0.14, sfx: Path | None = None, sfx_events: list | None = None, fontsdir: str | None = None, fps: int = FPS, crf: int = 18, preset: str = "medium", overlay=None, title_png: Path | None = None, title_dur: float = 1.8):
    """clips[i]の長さ = durs[i] + xf(最後を除く)。xfadeのoffsetは累積durs。
    クリップが多い(横長の長い動画で数百本)時は、先に20本ずつつないだ映像を作ってから合成する(1回のFFmpegで全部を開くとメモリが足りず止まる)。"""
    if len(clips) > CHUNK:
        body = _prerender(clips, durs, transitions, xf, out.parent / f"{out.stem}_body.mp4", fps)
        return assemble([body], [sum(durs)], [], xf, ass, narration, out, bgm=bgm, bgm_volume=bgm_volume, sfx=sfx, sfx_events=sfx_events, fontsdir=fontsdir, fps=fps, crf=crf, preset=preset,
                        overlay=overlay, title_png=title_png, title_dur=title_dur)
    n = len(clips); args = ["ffmpeg", "-y", "-v", "error"]
    for c in clips: args += ["-i", str(c)]
    args += ["-i", str(narration)]; ai = n
    if bgm: args += ["-stream_loop", "-1", "-i", str(bgm)]
    if sfx and not sfx_events and n > 1:                          # 旧方式: 場面転換ごとに同じ効果音
        cum = 0.0; sfx_events = []
        for i in range(n - 1): cum += durs[i]; sfx_events.append((max(cum - 0.1, 0), sfx, 0.35))
    groups: dict[str, list] = {}
    for t, pth, vol in sfx_events or []: groups.setdefault(str(pth), []).append((t, vol))
    sfx_inputs = list(groups)
    for pth in sfx_inputs: args += ["-i", pth]
    oi = None
    if overlay is not None and overlay.view:                       # キャラクタートラック(RGBAフレームをパイプで受け取る)
        vx, vy, vw, vh = overlay.view; oi = n + 1 + (1 if bgm else 0) + len(sfx_inputs)
        args += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{vw}x{vh}", "-r", str(fps), "-i", "-"]
    if title_png: args += ["-loop", "1", "-framerate", str(fps), "-t", f"{title_dur:.2f}", "-i", str(title_png)]
    ti = None
    if title_png:                                                  # 冒頭のタイトル表示(ポンと出てフェードで消える)
        ti = n + 1 + (1 if bgm else 0) + len(sfx_inputs) + (1 if overlay is not None and overlay.view else 0)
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
    if ti is None: f.append(f"[{src}]ass='{str(ass).replace(chr(92), '/').replace(':', chr(92) + ':')}'{fd}[vout]")
    else:
        f.append(f"[{src}]ass='{str(ass).replace(chr(92), '/').replace(':', chr(92) + ':')}'{fd}[va]")
        f.append(f"[{ti}:v]format=rgba,fade=t=out:st={max(title_dur - 0.3, 0):.2f}:d=0.3:alpha=1[tt]; [va][tt]overlay=0:0:eof_action=pass:format=auto[vout]")
    total = sum(durs); mix = [f"[{ai}:a]aresample=44100,aformat=channel_layouts=stereo,apad=whole_dur={total:.3f},asplit=2[nar][narsc]" if bgm else f"[{ai}:a]aresample=44100,aformat=channel_layouts=stereo,apad=whole_dur={total:.3f}[nar]"]       # apad: 読み上げの後(エンドカード)も音を続ける(動画の長さまで)
    labels = ["[nar]"]; idx = ai + 1
    if bgm:
        mix.append(f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={bgm_volume}[bg0]; [bg0][narsc]sidechaincompress=threshold=0.04:ratio=10:attack=15:release=400[bgd]"); labels.append("[bgd]"); idx += 1
    for gi, pth in enumerate(sfx_inputs):                          # 効果音: 種類ごとに分岐→時刻へ遅延→音量
        evs = groups[pth]; outs = "".join(f"[g{gi}s{i}]" for i in range(len(evs)))
        mix.append(f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,asplit={len(evs)}{outs}" if len(evs) > 1 else f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo[g{gi}s0]")
        for i, (t, vol) in enumerate(evs):
            ms = max(int(t * 1000), 0); mix.append(f"[g{gi}s{i}]volume={vol},adelay={ms}|{ms}[g{gi}d{i}]"); labels.append(f"[g{gi}d{i}]")
        idx += 1
    mix.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0,alimiter=limit=0.95,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    args += ["-filter_complex", ";".join(f + [m.replace('; ', ';') for m in mix]), "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}",
             "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-r", str(fps), "-pix_fmt", "yuv420p", "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    if oi is not None:
        from .character.preview import pump
        pump(args, overlay.frames())
    else: run(args, "assemble")
    return out

def still_clip(png: Path, sec: float, out: Path, fps: int = FPS, w: int | None = None, h: int | None = None) -> Path:
    w, h = w or W, h or H
    """静止画を sec 秒のクリップに(エンドカード用)。他のクリップと同じ形式(xfadeでつなげるように)。"""
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(fps), "-t", f"{sec:.3f}", "-i", str(png), "-vf", f"scale={w}:{h},format=yuv420p,setsar=1",
         "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an", str(out)], "still"); return out

def extract_frame(video: Path, t: float, dest: Path) -> Path:
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", str(dest)], "frame"); return dest
