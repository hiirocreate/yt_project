"""口パク: VOICEVOXのモーラ(音素)タイミングを使用。取得できない場合は音声の音量(RMS)から簡易口パク。アニメ風に形を絞り、コマ打ちで動かす(なめらかすぎる口パクは不気味なため)。"""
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

SIMPLE = {"closed": "closed", "small": "small", "open": "open", "wide": "open", "round": "small"}     # アニメ風に3形(閉/小/開)へまとめる

def weights(events: list[dict], fps: int, duration: float, min_hold: int | None = None, attack: float = 0.9, rate: float = 10.0) -> np.ndarray:
    """(フレーム数, 5形)の重み。口が流ちょうに動きすぎると気持ち悪いので、アニメの作画のように加減する:
    ①形は 閉/小/開 の3つだけ ②1秒に約rate回だけ形を決め直す(コマ打ち) ③どの形も最短 min_hold フレーム保持 ④ほぼパッと切り替える(ぬるぬる補間しない)。
    ⑤しゃべっている間は、開きっぱなし・閉じっぱなしが続かないよう、長い母音は 開→小 と軽く動かす。"""
    n = int(round(duration * fps)); target = ["closed"] * n; ev = sorted(events, key=lambda e: e["t0"]); k = 0
    for f in range(n):
        t = (f + 0.5) / fps
        while k < len(ev) and ev[k]["t1"] <= t: k += 1
        if k < len(ev) and ev[k]["t0"] <= t: target[f] = SIMPLE.get(ev[k]["shape"], "small")
    step = max(1, int(round(fps / max(rate, 1.0)))); hold = min_hold if min_hold is not None else max(2, int(round(fps * 0.11)))
    q = target[:]
    for f0 in range(0, n, step):                                  # コマ打ち: 区間内で一番多い形(同数なら開いている方)
        seg = target[f0:f0 + step]; best = max(set(seg), key=lambda x: (seg.count(x), x != "closed"))
        for f in range(f0, min(f0 + step, n)): q[f] = best
    run_len = 0
    for f in range(1, n):                                         # 長い母音: 開きっぱなしにせず小さく閉じる
        run_len = run_len + 1 if q[f] == q[f - 1] and q[f] != "closed" else 0
        if run_len and run_len % (step * 3) == 0 and q[f] == "open": q[f:f + step] = ["small"] * len(q[f:f + step])
    held = q[:]; cur, run = held[0], 1
    for f in range(1, n):                                         # 短すぎる形の切替を無視
        if held[f] != cur:
            if run < hold: held[f] = cur; run += 1; continue
            cur, run = held[f], 1
        else: run += 1
    W = np.zeros((n, len(SHAPES)), np.float32); prev = np.zeros(len(SHAPES), np.float32); prev[0] = 1
    for f in range(n):
        one = np.zeros(len(SHAPES), np.float32); one[SHAPES.index(held[f])] = 1; prev = prev + (one - prev) * attack; W[f] = prev
    return W
