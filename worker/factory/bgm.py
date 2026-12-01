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


SFX = {   # 自作効果音(ffmpeg合成・権利クリア)。kind: (式, 長さ秒, 後処理)
    "pop":    ("0.7*sin(2*PI*(520+1100*exp(-28*t))*t)*exp(-22*t)", 0.18, "highpass=f=200"),
    "ding":   ("0.38*sin(2*PI*1318.5*t)*exp(-5*t)+0.22*sin(2*PI*1975.5*t)*exp(-7*t)+0.12*sin(2*PI*2637*t)*exp(-9*t)", 0.7, "aecho=0.8:0.5:60:0.2"),
    "impact": ("0.95*sin(2*PI*(48+150*exp(-10*t))*t)*exp(-4.5*t)+0.25*(random(0)*2-1)*exp(-30*t)", 0.9, "lowpass=f=1800"),
    "tick":   ("0.55*sin(2*PI*2200*t)*exp(-55*t)+0.3*sin(2*PI*3300*t)*exp(-70*t)", 0.08, "highpass=f=800"),
    "question": ("0.45*sin(2*PI*(if(lt(t,0.09),880,1320))*t)*exp(-9*mod(t,0.09)/0.09*0.3)*if(lt(t,0.22),1,0)", 0.3, "highpass=f=300"),
    "coin":   ("0.35*sin(2*PI*(if(lt(t,0.07),988,1319))*t)*exp(-4*t)+0.15*sin(2*PI*2638*t)*exp(-8*t)", 0.5, "highpass=f=400"),
    "hit":    ("0.8*sin(2*PI*(90+260*exp(-18*t))*t)*exp(-9*t)+0.2*(random(0)*2-1)*exp(-40*t)", 0.4, "lowpass=f=3000"),
    "rise":   ("0.25*sin(2*PI*(300+900*t*t)*t)*min(1,t*6)*exp(-1.5*t)", 0.5, "lowpass=f=5000"),
}

def generate_sfx(kind: str, dest: Path) -> Path:
    expr, d, post = SFX[kind]; dest.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d={d}:c=stereo", "-af", f"{post},afade=t=out:st={d * 0.7:.3f}:d={d * 0.3:.3f}", str(dest)])
    return dest
