"""口パク: VOICEVOXのモーラ(音素)タイミングを使用。取得できない場合は音声の音量(RMS)から簡易口パク。不自然な高速開閉は抑制し、補間で滑らかにする。"""
from __future__ import annotations
import wave
import numpy as np

SHAPES = ("closed", "small", "open", "wide", "round")
VOWEL_SHAPE = {"a": "open", "i": "wide", "u": "round", "e": "small", "o": "round", "N": "closed", "cl": "closed", "pau": "closed", "sil": "closed"}
BILABIAL = set("mbp")

def moras_to_events(moras: list[dict], speed: float, offset: float = 0.0, pre: float = 0.0) -> list[dict]:
    """audio_queryのaccent_phrases内モーラ(consonant/vowel長)から [{t0,t1,shape}]。長さはspeedScaleで割る(VOICEVOXの仕様)。pauseは閉じ口。"""
    t = offset + pre / max(speed, 0.1); out = []
    for m in moras:
        cl = (m.get("consonant_length") or 0) / max(speed, 0.1); vl = (m.get("vowel_length") or 0) / max(speed, 0.1)
        if m.get("pause"): out.append({"t0": t, "t1": t + vl, "shape": "closed"}); t += vl; continue
        if cl and m.get("consonant"): out.append({"t0": t, "t1": t + cl, "shape": "closed" if m["consonant"] in BILABIAL else "small"}); t += cl
        out.append({"t0": t, "t1": t + vl, "shape": VOWEL_SHAPE.get(m.get("vowel", "a"), "small")}); t += vl
    return out

def amplitude_events(wav_path, hop: float = 1 / 30, offset: float = 0.0) -> list[dict]:
    """音素情報が無い場合の簡易口パク: 音量の大きさで 閉じ/小/大 を選ぶ。無音は閉じ口。"""
    with wave.open(str(wav_path)) as w:
        rate = w.getframerate(); width = w.getsampwidth(); data = np.frombuffer(w.readframes(w.getnframes()), dtype={1: np.int8, 2: np.int16}[width]).astype(np.float32)
        if w.getnchannels() > 1: data = data.reshape(-1, w.getnchannels()).mean(axis=1)
    data /= float(2 ** (8 * width - 1)); n = max(int(rate * hop), 1); frames = data[: len(data) // n * n].reshape(-1, n); rms = np.sqrt((frames ** 2).mean(axis=1))
    hi = max(float(np.percentile(rms, 90)), 1e-4); lvl = rms / hi; out = []
    for i, v in enumerate(lvl):
        shape = "closed" if v < 0.12 else "small" if v < 0.4 else "open" if v < 0.8 else "wide" if (i % 7 == 0) else "open"
        out.append({"t0": offset + i * hop, "t1": offset + (i + 1) * hop, "shape": shape})
    return out

def envelope(wav_path, fps: int = 30) -> np.ndarray:
    """フレームごとの音量(0-1)。口パクの同期検査にも使う。"""
    ev = amplitude_events(wav_path, 1 / fps); return np.array([{"closed": 0.0, "small": 0.35, "open": 1.0, "wide": 0.7, "round": 0.6}[e["shape"]] for e in ev])

def weights(events: list[dict], fps: int, duration: float, min_hold: int = 2, attack: float = 0.6) -> np.ndarray:
    """(フレーム数, 5形)の重み。①フレームごとの目標形 ②最短保持(2フレーム未満の開閉を抑制) ③指数平滑で補間。"""
    n = int(round(duration * fps)); target = ["closed"] * n; ev = sorted(events, key=lambda e: e["t0"]); k = 0
    for f in range(n):
        t = (f + 0.5) / fps
        while k < len(ev) and ev[k]["t1"] <= t: k += 1
        if k < len(ev) and ev[k]["t0"] <= t: target[f] = ev[k]["shape"]
    held = target[:]; cur, run = held[0], 1
    for f in range(1, n):                                         # 短すぎる形の切替を無視
        if held[f] != cur:
            if run < min_hold: held[f] = cur; run += 1; continue
            cur, run = held[f], 1
        else: run += 1
    W = np.zeros((n, len(SHAPES)), np.float32); prev = np.zeros(len(SHAPES), np.float32); prev[0] = 1
    for f in range(n):
        one = np.zeros(len(SHAPES), np.float32); one[SHAPES.index(held[f])] = 1; prev = prev + (one - prev) * attack; W[f] = prev
    return W
