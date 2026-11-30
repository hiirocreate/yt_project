"""モデルのプレビュー/動作テスト動画(表情・口形・瞬き・ジェスチャー・登場/退場を一通り確認)。"""
from __future__ import annotations
import subprocess, threading, tempfile
from pathlib import Path
from . import lipsync, motion, track as T

def render_preview(model: dict, d: Path, out: Path, seconds: float = 8.0, fps: int = 24) -> Path:
    puppet = T.Puppet(model, d, work_h=900); seq = ["open", "wide", "round", "small", "closed", "open", "wide", "closed"]
    ev = [{"t0": 0.4 + i * 0.28, "t1": 0.4 + (i + 1) * 0.28, "shape": s} for i, s in enumerate(seq * 3)]
    scenes = [T.SceneTL(0, 2.0, "neutral", "explain", "center"), T.SceneTL(2.0, 4.0, "smile", "joy", "left"), T.SceneTL(4.0, 6.0, "surprise", "surprise", "right"), T.SceneTL(6.0, seconds, "confused", "think", "bottom")]
    tr = T.Track(puppet, scenes, lipsync.weights(ev, fps, seconds), fps, seconds, seed=7)
    if not tr.view: raise RuntimeError("no visible frames")
    vx, vy, vw, vh = tr.view
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"gradients=s=1080x1920:d={seconds}:r={fps}:c0=0x1d2b64:c1=0x0b1020:speed=0.01", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{vw}x{vh}", "-r", str(fps), "-i", "-",
           "-filter_complex", f"[0:v][1:v]overlay=x={vx}:y={vy}:eof_action=pass:format=auto[v]", "-map", "[v]", "-t", f"{seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "veryfast", str(out)]
    pump(cmd, tr.frames()); return out

def pump(cmd: list[str], frames) -> None:
    """ffmpegの標準入力へRGBAフレームを流し込む(中間ファイルを作らない)。stderrは一時ファイルへ(デッドロック防止)。"""
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err)
        try:
            for fr in frames: p.stdin.write(fr)
        except BrokenPipeError: pass
        finally:
            try: p.stdin.close()
            except Exception: pass
        rc = p.wait()
        if rc: err.seek(0); raise RuntimeError("ffmpeg failed: " + err.read().decode(errors="ignore")[-500:])
