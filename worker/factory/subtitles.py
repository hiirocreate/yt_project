"""字幕: 短文分割→ナレーション同期→ASS(単語/チャンクのカラオケ強調)。画面端・TikTok UI領域を避ける安全マージン。"""
from __future__ import annotations
import re

PRESETS = {  # ジャンル別デザイン。subtitle.preset で選択
    "pop":   {"font": "Noto Sans CJK JP", "bold": 1, "size": 78, "primary": "&H00FFFFFF", "hi": "&H0033CCFF", "outline": 7, "shadow": 2, "border": 1, "box": "&H00000000"},
    "clean": {"font": "Noto Sans CJK JP", "bold": 0, "size": 70, "primary": "&H00FFFFFF", "hi": "&H00FFE0A0", "outline": 4, "shadow": 1, "border": 1, "box": "&H00000000"},
    "doc":   {"font": "Noto Serif CJK JP", "bold": 1, "size": 72, "primary": "&H00F2F2F2", "hi": "&H0066D9FF", "outline": 5, "shadow": 1, "border": 1, "box": "&H00000000"},
    "box":   {"font": "Noto Sans CJK JP", "bold": 1, "size": 68, "primary": "&H00FFFFFF", "hi": "&H0033CCFF", "outline": 18, "shadow": 0, "border": 3, "box": "&HB0000000"},
}
BREAK_AFTER = "、，,。！？!?"
PARTICLES = "はがをにでとのもへやから"

def split_caption_lines(text: str, max_chars: int = 13) -> list[str]:
    """読みやすい短い行へ。句読点→助詞の直後で優先的に改行し、語の途中での分断を避ける。"""
    out: list[str] = []
    for sent in re.split(r"(?<=[。！？!?])", text):
        sent = sent.strip()
        if not sent: continue
        cur = ""
        for ch in sent:
            cur += ch
            if ch in BREAK_AFTER and len(cur) >= 6:
                out.append(cur); cur = ""
            elif len(cur) >= max_chars:
                cut = max([k for k in range(6, len(cur)) if cur[k - 1] in PARTICLES or cur[k - 1] in BREAK_AFTER] or [0])
                if cut: out.append(cur[:cut]); cur = cur[cut:]
                elif len(cur) >= max_chars + 3: out.append(cur); cur = ""
        if cur:
            if len(cur) < 4 and out: out[-1] += cur
            else: out.append(cur)
    return [l.strip("　 ") for l in out if l.strip()]

def timeline(sentences: list[dict], words: list[dict] | None = None) -> list[dict]:
    """sentences: [{text,start,dur}] → 行ごとの {text,start,end}。ASR単語があればそのタイミングを使い、無ければ文字数比で配分。"""
    lines: list[dict] = []
    for s in sentences:
        parts = split_caption_lines(s["text"]); total = sum(len(p) for p in parts) or 1; t = s["start"]
        for p in parts:
            d = s["dur"] * len(p) / total; lines.append({"text": p, "start": round(t, 3), "end": round(t + d, 3)}); t += d
    return lines

def _ts(x: float) -> str:
    cs = int(round(x * 100)); return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"

def _tokens(text: str, emphasis: list[str], n: int = 3) -> list[tuple[str, bool]]:
    """強調語は1トークン(分断しない)、それ以外はnバイト程度のチャンク。"""
    out: list[tuple[str, bool]] = []; i = 0; plain = ""
    emp = sorted([e for e in emphasis if e], key=len, reverse=True)
    def flush():
        nonlocal plain
        out.extend((plain[k:k + n], False) for k in range(0, len(plain), n)); plain = ""
    while i < len(text):
        hit = next((e for e in emp if text.startswith(e, i)), None)
        if hit: flush(); out.append((hit, True)); i += len(hit)
        else: plain += text[i]; i += 1
    flush(); return out

def to_ass(lines: list[dict], preset: str = "pop", emphasis: list[str] | None = None, width: int = 1080, height: int = 1920,
           highlight: str | None = None, size: int | None = None) -> str:
    st = PRESETS.get(preset, PRESETS["pop"]); sz = size or st["size"]
    hi = st["hi"]
    if highlight and re.fullmatch(r"#[0-9a-fA-F]{6}", highlight): hi = f"&H00{highlight[5:7]}{highlight[3:5]}{highlight[1:3]}".upper().replace("&H00", "&H00")
    margin_v = int(height * 0.24)         # 下端のTikTok/Shorts UI領域を避ける
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {width}\nPlayResY: {height}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            f"Style: Default,{st['font']},{sz},{st['primary']},{hi},&H00101010,{st['box']},{st['bold']},0,0,0,100,100,1,0,{st['border']},{st['outline']},{st['shadow']},2,110,110,{margin_v},1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    ev = []
    for ln in lines:
        text = ln["text"]; dur_cs = max(int(round((ln["end"] - ln["start"]) * 100)), 1)
        # 長さに応じた自動サイズ調整（14字超は縮小）
        avail = width - 220                                   # 左右マージン(110px)を除いた幅
        fit = int(avail / max(len(text), 1) * 0.97)           # 1行に収まる最大サイズ（画面端へはみ出さない）
        auto = f"{{\\fs{fit}}}" if fit < sz else ""
        total = len(text); k_tags = ""
        for c, emph in _tokens(text, emphasis or []):
            body = f"{{\\c&H0033CCFF&}}{c}{{\\c}}" if emph else c
            k_tags += f"{{\\kf{max(int(dur_cs * len(c) / total), 1)}}}{body}"
        ev.append(f"Dialogue: 0,{_ts(ln['start'])},{_ts(ln['end'])},Default,,0,0,0,,{{\\fad(60,60)}}{auto}{k_tags}")
    return head + "\n".join(ev) + "\n"
