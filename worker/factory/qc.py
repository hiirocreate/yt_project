"""完成動画の品質検査。失敗した項目は原因を記録し、再編集または保留へ。"""
from __future__ import annotations
import re, subprocess
from pathlib import Path
from .render import probe

def _ff(args: list[str]) -> str:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + args, capture_output=True, text=True); return r.stderr

def parse_black(stderr: str) -> float: return sum(float(x) for x in re.findall(r"black_duration:([\d.]+)", stderr))
def parse_silences(stderr: str) -> list[float]: return [float(x) for x in re.findall(r"silence_duration: ([\d.]+)", stderr)]
def parse_lufs(stderr: str) -> float | None:
    m = re.findall(r"\bI:\s+(-?[\d.]+)\s+LUFS", stderr); return float(m[-1]) if m else None

def run_checks(video: Path, cfg: dict, expect: dict) -> dict:
    """expect: {min_sec,max_sec,narration_sec,ass_path,license_problems:[str],asr:{ratio,missing_terms}|None}"""
    checks: list[dict] = []
    def add(name, ok, detail="", sev="error"): checks.append({"name": name, "passed": bool(ok), "detail": detail, "severity": sev})
    try: p = probe(video)
    except Exception as e: add("ファイル破損", False, str(e)[:200]); return {"passed": False, "checks": checks}
    v = next((s for s in p["streams"] if s["codec_type"] == "video"), None); a = next((s for s in p["streams"] if s["codec_type"] == "audio"), None)
    dur = float(p["format"]["duration"]); size = int(p["format"].get("size", 0))
    extra = float(expect.get("extra_sec") or 0)                    # エンドカードなど本編以外の秒数
    in_range = expect["min_sec"] - 3 <= dur - extra <= expect["max_sec"] + 5
    add("動画尺", in_range, f"{dur:.1f}秒 (基準{expect['min_sec']}〜{expect['max_sec']}秒)", "warning" if 15 <= dur <= (3600 if tuple(expect.get("size") or ()) == (1920, 1080) else 180) else "error")      # Shortsとして成立する長さなら警告のみ
    add("解像度", bool(v) and (v["width"], v["height"]) == tuple(expect.get("size") or (1080, 1920)), f"{v and v['width']}x{v and v['height']}")
    fr = eval(v["r_frame_rate"]) if v and "/" in v.get("r_frame_rate", "") else 0   # noqa: S307 (ffprobeの "30/1" 形式のみ)
    add("フレームレート", abs(fr - 30) < 0.5, f"{fr:.2f}fps")
    add("コーデック", bool(v) and v["codec_name"] == "h264" and bool(a) and a["codec_name"] == "aac", f"{v and v['codec_name']}/{a and a['codec_name']}")
    add("音声の有無", a is not None)
    add("ファイルサイズ", size > 300_000, f"{size/1e6:.1f}MB")
    dec = _ff(["-v", "error", "-i", str(video), "-f", "null", "-"]); add("映像の破損(デコード)", not dec.strip(), dec.strip()[:200])
    blk = parse_black(_ff(["-i", str(video), "-vf", "blackdetect=d=0.4:pix_th=0.10", "-an", "-f", "null", "-"]))
    add("黒画面の長さ", blk <= cfg["max_black_sec"], f"合計{blk:.1f}秒")
    sil = parse_silences(_ff(["-i", str(video), "-af", "silencedetect=n=-45dB:d=1.0", "-vn", "-f", "null", "-"]))
    add("不自然な無音", all(s <= cfg["max_silence_sec"] for s in sil), f"最長{max(sil, default=0):.1f}秒")
    lufs = parse_lufs(_ff(["-i", str(video), "-af", "ebur128=peak=true", "-vn", "-f", "null", "-"]))
    add("音量(LUFS)", lufs is not None and cfg["min_lufs"] <= lufs <= cfg["max_lufs"], f"{lufs}")
    if a and expect.get("narration_sec"): add("映像と音声の同期", abs(float(a.get("duration") or dur) - dur) < 0.35 and abs(dur - extra - expect["narration_sec"]) < 2.5, f"video={dur:.1f}s narration={expect['narration_sec']:.1f}s" + (f" +終わり{extra:.0f}s" if extra else ""))
    ass = Path(expect["ass_path"]) if expect.get("ass_path") else None
    if expect.get("no_subtitles"): add("字幕の欠落", True, "まとめ形式(本文はレスのカードで表示)")
    elif ass and ass.exists():
        ends = re.findall(r"Dialogue: 0,[\d:.]+,(\d+):(\d+):([\d.]+),", ass.read_text()); last = max((int(h) * 3600 + int(m) * 60 + float(s) for h, m, s in ends), default=0)
        add("字幕の欠落", len(ends) >= 5 and last >= 0.8 * (expect.get("narration_sec") or dur), f"{len(ends)}行 / 最終{last:.1f}秒")
    else: add("字幕の欠落", False, "字幕ファイルがありません")
    add("素材の利用権", not expect.get("license_problems"), "; ".join(expect.get("license_problems") or []))
    asr = expect.get("asr")
    if asr is not None: add("台本との整合性(ASR)", asr["ratio"] >= cfg["asr_min_ratio"] and not asr["missing_terms"], f"一致率{asr['ratio']} 欠落語{asr['missing_terms']}")
    else: add("台本との整合性(ASR)", True, "ASR未実行（faster-whisper未導入）", "warning")
    passed = all(c["passed"] or c["severity"] == "warning" for c in checks)
    return {"passed": passed, "checks": checks, "duration": dur, "lufs": lufs}
