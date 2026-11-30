"""BGM/効果音: ライブラリ素材が無くても動くよう、ffmpegで自作(権利クリア)したアンビエントBGMとwhoosh効果音を生成。
自作素材は共通素材ライブラリへ license='自作(CC0相当)' として登録され、SHA-256で重複登録されない。"""
from __future__ import annotations
import subprocess
from pathlib import Path

CHORDS = {"calm": [196.0, 246.94, 293.66, 392.0], "upbeat": [261.63, 329.63, 392.0, 523.25], "tense": [185.0, 220.0, 277.18, 329.63], "cinematic": [130.81, 196.0, 261.63, 311.13]}

def run(cmd: list[str]):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: raise RuntimeError(f"ffmpeg failed: {r.stderr[-400:]}")

def generate_bgm(mood: str, seconds: int, dest: Path) -> Path:
    notes = CHORDS.get(mood, CHORDS["calm"]); expr = "+".join(f"{0.22 / len(notes):.3f}*sin(2*PI*{f}*t)*(0.6+0.4*sin(2*PI*{0.07 + i * 0.03}*t))" for i, f in enumerate(notes))
    pulse = "+0.05*sin(2*PI*55*t)*pow(max(0,sin(2*PI*1.9*t)),6)" if mood in ("upbeat", "tense") else ""
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc='({expr}){pulse}':s=44100:d={seconds}:c=stereo", "-af",
         f"lowpass=f=2800,aecho=0.8:0.7:420|700:0.35|0.25,afade=t=in:d=2,afade=t=out:st={max(seconds - 3, 0)}:d=3,loudnorm=I=-24:TP=-3", "-ar", "44100", str(dest)])
    return dest

def generate_whoosh(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anoisesrc=d=0.6:c=pink:r=44100:a=0.5", "-af",
         "highpass=f=400,lowpass=f=6000,afade=t=in:d=0.25,afade=t=out:st=0.25:d=0.35,volume=0.8", str(dest)])
    return dest
