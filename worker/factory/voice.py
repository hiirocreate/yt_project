"""VOICEVOX Engine (CPU, GitHub Actionsのserviceコンテナ) による日本語音声。文単位に合成して正確なタイミングを得る。
商用利用条件・クレジットは話者ごとに異なる: genres.voice.credit に「VOICEVOX:話者名」を設定し、説明欄へ自動挿入する。"""
from __future__ import annotations
import io, re, wave
from pathlib import Path
from .http import Http
from .reading import normalize

def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+", text.strip())          # 英語などは「. 」でも区切る(3.5 のような数字は切らない)
    return [p.strip() for p in parts if p.strip()]

class Voicevox:
    def __init__(self, base: str, http: Http | None = None): self.base, self.http = base.rstrip("/"), http or Http()

    def alive(self) -> bool:
        try: self.http.request("GET", f"{self.base}/version", retries=0, timeout=5, service="voicevox"); return True
        except Exception: return False

    def speakers(self) -> list[dict]:
        """話者(モデル)とスタイルの一覧: [{name, styles:[{name,id}]}]（管理画面で名前から選ぶため）。"""
        r = self.http.json("GET", f"{self.base}/speakers", service="voicevox")
        return [{"name": sp["name"], "styles": [{"name": st["name"], "id": st["id"]} for st in sp.get("styles", []) if st.get("type", "talk") == "talk"]} for sp in r if any(st.get("type", "talk") == "talk" for st in sp.get("styles", []))]

    def synth_ex(self, text: str, v: dict) -> tuple[bytes, dict]:
        """音声と、口パク用のクエリ(モーラ/音素タイミング)を返す。"""
        sp = int(v.get("speaker", 3))
        q = self.http.json("POST", f"{self.base}/audio_query", params={"text": text, "speaker": sp}, service="voicevox")
        q.update({"speedScale": v.get("speed", 1.0), "pitchScale": v.get("pitch", 0.0), "intonationScale": v.get("intonation", 1.0), "volumeScale": v.get("volume", 1.0),
                  "prePhonemeLength": 0.05, "postPhonemeLength": 0.1, "outputSamplingRate": 24000, "outputStereo": False})
        wav = self.http.request("POST", f"{self.base}/synthesis", params={"speaker": sp}, json=q, service="voicevox", timeout=300).content
        return wav, q

    def synth(self, text: str, v: dict) -> bytes: return self.synth_ex(text, v)[0]

class GeminiTTS:
    """外国語の読み上げ(Gemini 3.8 Flash TTS)。30種の声・130言語。文ごとに合成して正確なタイミングを得る(VOICEVOXと同じ使い方)。
    口パク用の音素時刻は返さない(音量から口パクを作る)。style: 読み方の指示(楽しげに・驚いて など。読み上げられない)。"""
    lang_ja = False
    MODEL = "gemini-3.8-flash-tts"
    def __init__(self, key: str, http: Http | None = None, model: str | None = None): self.key, self.http, self.model = key, http or Http(), model or self.MODEL

    def alive(self) -> bool: return bool(self.key)

    def synth(self, text: str, v: dict) -> bytes:
        import base64
        from .llm import GEMINI
        item = {"type": "text", "text": text}
        if v.get("style"): item["annotations"] = [{"type": "speech_metadata", "style": v["style"]}]
        body = {"model": self.model, "input": [{"type": "user_input", "content": [item]}],
                "response_format": {"type": "audio", "mime_type": "audio/l16", "sample_rate": 24000},
                "generation_config": {"speech_config": [{"voice": v.get("tts_voice") or "Kore"}]}}
        r = self.http.json("POST", f"{GEMINI}/interactions", headers={"x-goog-api-key": self.key}, json=body, service="gemini-tts", timeout=180)
        data = next((c.get("data") for st in (r.get("steps") or []) for c in (st.get("content") or []) if isinstance(c, dict) and c.get("data")), None) \
            or (r.get("output_audio") or {}).get("data")
        if not data: raise RuntimeError("Gemini TTS: 音声が返りませんでした")
        pcm = base64.b64decode(data)
        if pcm[:4] == b"RIFF": rate, width, pcm = _wav_info(pcm)                   # WAVで返ってきた時はヘッダを外す
        sp = float(v.get("speed", 1.0))
        if abs(sp - 1.0) > 0.03: pcm = _atempo(pcm, sp)                           # 話速(音の高さは変えない)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
        return buf.getvalue()

def _atempo(pcm: bytes, speed: float) -> bytes:
    import subprocess
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-", "-filter:a", f"atempo={max(0.5, min(speed, 2.0)):.3f}", "-f", "s16le", "-"],
                       input=pcm, capture_output=True)
    return r.stdout if r.returncode == 0 and r.stdout else pcm

def _say(engine, s: str, dictionary) -> str:
    """日本語だけ読み辞書・読み方の補正をかける(外国語の文はそのまま読む)。"""
    return normalize(s, dictionary) if getattr(engine, "lang_ja", True) else s

def _wav_info(b: bytes) -> tuple[int, int, bytes]:
    with wave.open(io.BytesIO(b)) as w: return w.getframerate(), w.getsampwidth(), w.readframes(w.getnframes())

def build_narration(engine: Voicevox, narration: str, voice: dict, dest: Path, dictionary: dict[str, str] | None = None, lead: float = 0.3, tail: float = 0.8) -> dict:
    """文ごとに合成 → 間(pause)を挟んで連結 → wav保存。戻り値: 各文の開始/長さ。"""
    sents = split_sentences(narration); pause = float(voice.get("pause", 0.35)); timings = []; pcm = b""; rate = 24000; width = 2; t = lead
    events: list[dict] = []
    for s in sents:
        spoken = _say(engine, s, dictionary)
        if not re.sub(r"[\s。、！？!?…ー・「」]", "", spoken): frames, q = b"\x00" * int(rate * 0.45) * width, None      # 読む文字が無い文
        else:
            if hasattr(engine, "synth_ex"): wav, q = engine.synth_ex(spoken, voice)
            else: wav, q = engine.synth(spoken, voice), None
            rate, width, frames = _wav_info(wav)
        dur = len(frames) / (rate * width); tm = {"text": s, "start": round(t, 3), "dur": round(dur, 3)}
        if q: tm["spans"] = _spans(q, dur, t)
        timings.append(tm)
        if q: events += _mora_events(q, float(voice.get("speed", 1.0)), t)
        gap = b"\x00" * int(rate * pause) * width; pcm += frames + gap; t += dur + pause
    pcm = b"\x00" * int(rate * lead) * width + pcm + b"\x00" * int(rate * tail) * width; t += tail
    dest.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest), "wb") as w: w.setnchannels(1); w.setsampwidth(width); w.setframerate(rate); w.writeframes(pcm)
    return {"path": dest, "duration": round(t, 3), "sentences": timings, "mouth_events": events}

def build_dialogue(engine: Voicevox, items: list[dict], dest: Path, dictionary: dict[str, str] | None = None, lead: float = 0.3, tail: float = 0.8, pause: float = 0.28) -> dict:
    """掛け合い: items=[{text, voice, speaker}] をセリフごとに話者の声で合成して連結。口パクは話者ごとに分けて返す。"""
    timings, pcm, rate, width, t = [], b"", 24000, 2, lead; by: dict[str, list] = {}; allev: list = []
    for it in items:
        v = it["voice"]; spoken = _say(engine, it["text"], dictionary)
        if not re.sub(r"[\s。、！？!?…ー・「」]", "", spoken):          # 「ｗｗｗ」だけのレスなど、読む文字が無い → 短い間だけ
            frames, q = b"\x00" * int(rate * 0.45) * width, None; dur = 0.45
        else:
            if hasattr(engine, "synth_ex"): wav, q = engine.synth_ex(spoken, v)
            else: wav, q = engine.synth(spoken, v), None
            rate, width, frames = _wav_info(wav); dur = len(frames) / (rate * width)
        tm = {"text": it["text"], "start": round(t, 3), "dur": round(dur, 3), "speaker": it["speaker"]}
        if q: tm["spans"] = _spans(q, dur, t); ev = _mora_events(q, float(v.get("speed", 1.0)), t); by.setdefault(it["speaker"], []).extend(ev); allev += ev
        timings.append(tm); gap = float(v.get("pause", pause)); pcm += frames + b"\x00" * int(rate * gap) * width; t += dur + gap
    pcm = b"\x00" * int(rate * lead) * width + pcm + b"\x00" * int(rate * tail) * width; t += tail
    dest.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest), "wb") as w: w.setnchannels(1); w.setsampwidth(width); w.setframerate(rate); w.writeframes(pcm)
    return {"path": dest, "duration": round(t, 3), "sentences": timings, "mouth_events": allev, "mouth_events_by": by}

def _spans(q: dict, dur: float, offset: float) -> list[list[float]]:
    """audio_query から「声が出ている区間」(息継ぎ=pause_moraで区切る)の絶対時刻を返す。字幕のカラオケ同期に使う。
    audio_queryの長さは話速適用前の値なので、実際のwavの長さに合わせて全体を伸縮する。"""
    t = float(q.get("prePhonemeLength", 0.1)); spans: list[list[float]] = []; cur = None
    for ap in q.get("accent_phrases", []):
        for m in ap.get("moras", []):
            d = float(m.get("consonant_length") or 0) + float(m.get("vowel_length") or 0)
            if cur is None: cur = [t, t]
            t += d; cur[1] = t
        pm = ap.get("pause_mora")
        if pm:
            if cur: spans.append(cur); cur = None
            t += float(pm.get("vowel_length") or 0)
    if cur: spans.append(cur)
    total = t + float(q.get("postPhonemeLength", 0.1))
    k = dur / total if total > 0 else 1.0
    return [[round(offset + a * k, 3), round(offset + b * k, 3)] for a, b in spans]

def _mora_events(q: dict, speed: float, offset: float) -> list[dict]:
    """audio_queryのアクセント句→口形イベント(絶対時刻)。音素情報が無い場合は空(呼び出し側が音量から簡易口パクに切替)。"""
    from .character.lipsync import moras_to_events
    moras = []
    for ap in q.get("accent_phrases", []):
        moras += ap.get("moras", [])
        if ap.get("pause_mora"): moras.append({"pause": True, "vowel": "pau", "vowel_length": ap["pause_mora"].get("vowel_length", 0)})
    return moras_to_events(moras, speed, offset, float(q.get("prePhonemeLength", 0)))


def sync_speakers(db, engine: Voicevox) -> int:
    """VOICEVOXの話者一覧を system_settings.voicevox_speakers に保存する（失敗しても制作は止めない）。"""
    import datetime as dt
    lst = engine.speakers(); db.set_setting("voicevox_speakers", {"list": lst, "synced_at": dt.datetime.now(dt.timezone.utc).isoformat()}); return len(lst)

def prepend_title(engine: Voicevox, res: dict, title: str, voice: dict, dictionary: dict[str, str] | None = None, lead: float = 0.3, gap: float = 0.45) -> dict:
    """タイトルコール: 冒頭にタイトルの読み上げ(メインキャラの声)を足し、以降の全タイミング(文・口パク・字幕用の区間)をその分だけ後ろへずらす。
    戻り値の res["title_dur"] = タイトル画面を出しておく長さ(読み上げが終わって一呼吸まで)。"""
    if not title.strip(): return res
    if hasattr(engine, "synth_ex"): tw, _ = engine.synth_ex(_say(engine, title, dictionary), voice)
    else: tw = engine.synth(_say(engine, title, dictionary), voice)
    path = Path(res["path"]); rate, width, tf = _wav_info(tw)
    with wave.open(str(path)) as w: r0, w0, body = w.getframerate(), w.getsampwidth(), w.readframes(w.getnframes())
    if (r0, w0) != (rate, width): return res                                  # 形式が違う時は付けない(安全側)
    shift = lead + len(tf) / (rate * width) + gap
    pcm = b"\x00" * int(rate * lead) * width + tf + b"\x00" * int(rate * gap) * width + body
    with wave.open(str(path), "wb") as w: w.setnchannels(1); w.setsampwidth(width); w.setframerate(rate); w.writeframes(pcm)
    def sh(ev): return {**ev, "t0": round(ev["t0"] + shift, 3), "t1": round(ev["t1"] + shift, 3)}
    for s in res["sentences"]:
        s["start"] = round(s["start"] + shift, 3)
        if s.get("spans"): s["spans"] = [[round(a + shift, 3), round(b + shift, 3)] for a, b in s["spans"]]
    res["mouth_events"] = [sh(e) for e in res.get("mouth_events") or []]
    if res.get("mouth_events_by"): res["mouth_events_by"] = {k: [sh(e) for e in v] for k, v in res["mouth_events_by"].items()}
    res["duration"] = round(res["duration"] + shift, 3); res["title_dur"] = round(shift - gap * 0.4, 3); return res

# ------------------------------------------------------------------ 感情に合わせた読み方(キャラのセリフ)
# 抑揚(intonation)・高さ(pitch)・速さ(speed)を少しずつ変えて、機械的な一本調子を避ける
EMO_PROSODY = {"neutral": (1.25, 0.0, 1.0), "smile": (1.38, 0.02, 1.03), "surprise": (1.5, 0.05, 1.07), "angry": (1.4, -0.01, 1.07), "panic": (1.45, 0.03, 1.12),
               "sad": (0.95, -0.03, 0.93), "cry": (1.0, -0.02, 0.91), "depressed": (0.9, -0.04, 0.9), "confused": (1.28, 0.01, 0.97), "serious": (1.08, -0.01, 0.97),
               "smug": (1.32, -0.01, 0.98), "mock": (1.38, 0.0, 1.0)}
# VOICEVOXの声のスタイル名から感情に合うものを選ぶ(その声にあれば)
STYLE_WORDS = {"smile": ["喜び", "あまあま", "楽々", "たのしい", "わーい", "ハイテンション"], "angry": ["ツンギレ", "おこ", "怒り", "ツンツン"], "sad": ["悲しみ", "かなしい", "泣き"],
               "cry": ["びえーん", "泣き", "悲しみ"], "panic": ["びくびく", "恐怖", "焦り"], "depressed": ["悲しみ", "かなしい"], "smug": ["ツンツン", "セクシー"], "mock": ["ツンツン"]}

def emotional_voice(v: dict, emotion: str | None, text: str, speakers: list | None = None) -> dict:
    """セリフの感情と文末(！・？)から読み方を調整した声の設定を返す。"""
    e = emotion if emotion in EMO_PROSODY else "neutral"; it, pi, sp = EMO_PROSODY[e]
    t = text.strip()
    if re.search(r"[？?]$", t): it += 0.12; pi += 0.02                       # 問いかけは語尾を上げぎみに
    elif re.search(r"[！!]$", t): it += 0.1; sp *= 1.03
    if len(t) <= 6: sp *= 1.05                                              # 短い相づちは軽く速く
    out = {**v, "intonation": round(float(v.get("intonation", 1.0)) * it, 3), "pitch": round(float(v.get("pitch", 0.0)) + pi, 3), "speed": round(float(v.get("speed", 1.0)) * sp, 3)}
    words = STYLE_WORDS.get(e)
    if words and speakers:
        sid = int(v.get("speaker", -1))
        for spk in speakers:
            styles = spk.get("styles") or []
            if any(int(s.get("id", -2)) == sid for s in styles):
                hit = next((s for w in words for s in styles if w in (s.get("name") or "")), None)
                if hit: out["speaker"] = int(hit["id"])
                break
    return out
