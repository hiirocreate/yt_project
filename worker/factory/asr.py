"""Whisper系ASR(faster-whisper, CPU)。(1)単語タイミング取得 (2)生成音声の再認識による読み間違い検査。"""
from __future__ import annotations
import difflib, re, unicodedata
from pathlib import Path

def _n(s: str) -> str: return re.sub(r"[\s\W_]+", "", unicodedata.normalize("NFKC", s)).lower()

def transcribe(path: Path, model_size: str = "small", model=None) -> dict:
    """戻り値: {text, words:[{w,start,end}]}。faster-whisper未導入なら ImportError。"""
    if model is None:
        from faster_whisper import WhisperModel
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segs, _ = model.transcribe(str(path), language="ja", word_timestamps=True, vad_filter=False)
    words, text = [], []
    for s in segs:
        text.append(s.text)
        for w in (s.words or []): words.append({"w": w.word, "start": float(w.start), "end": float(w.end)})
    return {"text": "".join(text), "words": words}

CRIT = re.compile(r"[0-9０-９一二三四五六七八九十百千万億兆]+")

def compare(script: str, heard: str, critical_terms: list[str] | None = None) -> dict:
    """台本と再認識の一致率。重要語(固有名詞・数値)が認識結果に無ければ mismatches に記録（保留判定に使う）。"""
    a, b = _n(script), _n(heard)
    ratio = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0
    miss = [t for t in (critical_terms or []) if _n(t) and _n(t) in a and _n(t) not in b]      # 台本で読まれる重要語だけを確認
    return {"ratio": round(ratio, 3), "missing_terms": miss}
