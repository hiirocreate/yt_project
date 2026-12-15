"""字幕: 文節分割 → 音声(VOICEVOXのモーラ時刻)に同期 → ASS。
- 文節(助詞・送り仮名までを1かたまり)単位で改行し、語の途中で切らない
- 1画面に最大2行。読み上げ中の文節から順に色が変わる(カラオケ)。強調語は別色で、読まれた時に色が変わる
- 画面端・TikTok/ShortsのUI領域を避ける安全マージン"""
from __future__ import annotations
import re

PRESETS = {  # ジャンル別デザイン。subtitle.preset で選択。base=読む前の色 / hi=読んだ後の色 / emph=強調語
    "pop":   {"font": "Noto Sans CJK JP", "bold": 1, "size": 92, "base": "&H00FFFFFF", "hi": "&H0033D7FF", "emph": "&H004E5BFF", "outline": 7, "shadow": 2, "border": 1, "box": "&H00000000"},
    "clean": {"font": "Noto Sans CJK JP", "bold": 0, "size": 86, "base": "&H00FFFFFF", "hi": "&H00FFE0A0", "emph": "&H0066CCFF", "outline": 4, "shadow": 1, "border": 1, "box": "&H00000000"},
    "doc":   {"font": "Noto Serif CJK JP", "bold": 1, "size": 88, "base": "&H00F2F2F2", "hi": "&H0066D9FF", "emph": "&H004E5BFF", "outline": 5, "shadow": 1, "border": 1, "box": "&H00000000"},
    "box":   {"font": "Noto Sans CJK JP", "bold": 1, "size": 84, "base": "&H00FFFFFF", "hi": "&H0033CCFF", "emph": "&H004E5BFF", "outline": 18, "shadow": 0, "border": 3, "box": "&HB0000000"},
}
PUNCT = "、，,。．！？!?…"
CLOSE = "」』）)】〉》"
OPEN = "「『（(【〈《"
SMALL = "ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶー"
MAX_LINE = 10          # 1行の目安文字数
MAX_BLOCK = 20         # 1画面(2行)の目安文字数

def _kind(c: str) -> str:
    if "぀" <= c <= "ゟ": return "h"
    if "゠" <= c <= "ヿ" or c == "ー": return "k"
    if "一" <= c <= "鿿" or c in "々〆ヶ": return "K"
    if c.isdigit() or c in "０１２３４５６７８９.,％%": return "d"
    if c.isascii() and c.isalpha(): return "a"
    if c in PUNCT or c in CLOSE: return "p"
    if c in OPEN: return "o"
    return "x"

def _latin(c: str) -> bool: return c.isascii() or "À" <= c <= "ɏ"

def is_latin(text: str) -> bool:
    """英語・スペイン語などの文(単語をスペースで区切る言語)か。"""
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum(1 for c in letters if _latin(c)) / len(letters) > 0.6

def wlen(p: str) -> float:
    """画面上の幅の目安(全角1文字=1、半角の英字=0.55)。日本語と外国語で同じ行の長さの基準を使う。"""
    return sum(0.55 if _latin(c) else 1.0 for c in p)

def phrases(text: str) -> list[str]:
    """文節に近い単位へ分割(辞書不要の簡易版)。ひらがなの後に漢字/カタカナ/数字/英字が来たら区切る。
    数字+単位、カタカナ語、送り仮名・助詞、閉じ括弧・句読点は前に付ける。外国語(英語など)は単語ごと(後ろのスペース込み)。"""
    if is_latin(text): return re.findall(r"\S+\s*", text)
    out: list[str] = []; cur = ""
    for i, c in enumerate(text):
        k = _kind(c); prev = _kind(text[i - 1]) if i else ""
        brk = False
        if cur:
            if prev == "p" and k not in ("p",): brk = True                                   # 句読点の後
            elif k == "o": brk = True                                                        # 開き括弧の前
            elif prev == "h" and k in ("K", "k", "d", "a") and c not in SMALL:              # 助詞/送り仮名の後に次の語
                run = len(re.search(r"[ぁ-ゖ]*$", cur).group(0))
                # 漢字+送り仮名1字+漢字(作り話・言い伝え・取り扱い)は1語とみなす。助詞1字なら区切る
                brk = not (run == 1 and cur[-1] not in "のがはをにでともへやか" and len(cur) >= 2 and _kind(cur[-2]) == "K")
            elif prev in ("k", "a") and k == "K" and len(cur) >= 4: brk = True               # 長いカタカナ語+漢字
        if brk: out.append(cur); cur = ""
        cur += c
    if cur: out.append(cur)
    # 極端に短い文節(1文字)は隣とまとめる
    merged: list[str] = []
    for p in out:
        if merged and (len(p) == 1 and _kind(p) != "o" or _kind(p[0]) == "p"): merged[-1] += p
        else: merged.append(p)
    # 長すぎる文節(ひらがなの連続など)は、真ん中に近い助詞・て形の後ろで分ける
    out2: list[str] = []
    for p in merged:
        while len(p) > MAX_LINE + 3:
            cands = [k for k in range(4, len(p) - 3) if p[k - 1] in "をにがはでとて、" and _kind(p[k]) != "p" and p[k] not in SMALL]
            if not cands: break
            k = min(cands, key=lambda k: abs(k - len(p) / 2)); out2.append(p[:k]); p = p[k:]
        out2.append(p)
    return out2

def mora_weight(c: str) -> float:
    """1文字あたりのおおよその読み時間(モーラ数)。音声の時刻を文字へ配分するのに使う。"""
    k = _kind(c)
    if c in SMALL and c != "ー": return 0.15
    if c == " ": return 0.15
    return {"h": 1.0, "k": 1.0, "K": 1.8, "d": 2.0, "a": 1.3, "p": 0.0, "o": 0.0}.get(k, 0.6)

def _strip_end(s: str) -> str:
    return s.rstrip("。．").strip("　 ") or s

def blocks(text: str) -> list[list[str]]:
    """文 → 画面ごとの文節リスト(最大2行ぶん)。句読点・文の区切りを優先。"""
    ps = phrases(text); out: list[list[str]] = []; cur: list[str] = []; n = 0
    for p in ps:
        if cur and n + wlen(p) > MAX_BLOCK: out.append(cur); cur = []; n = 0
        cur.append(p); n += wlen(p)
        if p.rstrip()[-1:] in PUNCT and n >= MAX_LINE: out.append(cur); cur = []; n = 0
    if cur:
        if out and n <= 3 and sum(wlen(x) for x in out[-1]) + n <= MAX_BLOCK + 4: out[-1] += cur
        else: out.append(cur)
    return out

def wrap(ps: list[str]) -> list[list[str]]:
    """文節を1〜2行へ。長ければ真ん中に近い文節の切れ目で改行(行頭禁則は文節分割で回避済み)。"""
    total = sum(wlen(p) for p in ps)
    if total <= MAX_LINE + 1 or len(ps) == 1: return [ps]
    best, cut, acc = None, 1, 0
    for i in range(1, len(ps)):
        acc += wlen(ps[i - 1]); score = abs(total / 2 - acc) - (3 if ps[i - 1].rstrip()[-1:] in PUNCT else 0)
        if best is None or score < best: best, cut = score, i
    return [ps[:cut], ps[cut:]]

def char_times(text: str, start: float, end: float, spans: list[tuple[float, float]] | None = None) -> list[tuple[float, float]]:
    """各文字の読み上げ時刻。spans=VOICEVOXの「息継ぎで区切られた区間」(読点の数と一致すれば区間ごとに配分)。"""
    segs = [m for m in re.findall(r"[^、，,]+[、，,]?", text)] or [text]
    if not spans or len(spans) != len(segs): spans, segs = [(start, end)], [text]
    out: list[tuple[float, float]] = []
    for seg, (a, b) in zip(segs, spans):
        w = [mora_weight(c) for c in seg]; tot = sum(w) or 1.0; t = a
        for x in w:
            d = (b - a) * x / tot; out.append((t, t + d)); t += d
    return out

def timeline(sentences: list[dict], words: list[dict] | None = None) -> list[dict]:
    """sentences: [{text,start,dur,spans?,speaker?}] → 画面ごとの {start,end,lines:[[(文節,開始,終了)]],si,speaker,first,last}。"""
    out: list[dict] = []
    for si, s in enumerate(sentences):
        text = s["text"]; st, en = float(s["start"]), float(s["start"]) + float(s["dur"])
        ct = char_times(text, st, en, [tuple(x) for x in s.get("spans") or []] or None); i = 0; bl = blocks(text)
        for bi, blk in enumerate(bl):
            lines = []
            for ln in wrap(blk):
                row = []
                for p in ln:
                    a = ct[i][0]; b = ct[i + len(p) - 1][1]; row.append((p, a, b)); i += len(p)
                lines.append(row)
            out.append({"start": lines[0][0][1], "end": lines[-1][-1][2], "lines": lines, "text": "".join(p for ln in lines for p, _, _ in ln),
                        "si": si, "speaker": s.get("speaker"), "sentence": text, "first": bi == 0, "last": bi == len(bl) - 1})
    # 画面の切り替えで空白が出ないよう、次の画面の開始まで表示を延長(最大0.6秒)
    for a, b in zip(out, out[1:]): a["end"] = max(a["end"], min(b["start"], a["end"] + 0.6))
    if out: out[-1]["end"] += 0.4
    return out

def split_caption_lines(text: str, max_chars: int = 13) -> list[str]:
    """互換: 表示行の文字列リスト。"""
    return ["".join(ln) for blk in blocks(text) for ln in wrap(blk)]

def _ts(x: float) -> str:
    cs = int(round(max(x, 0) * 100)); return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"

def _bgr(hex_: str) -> str:
    return f"&H00{hex_[5:7]}{hex_[3:5]}{hex_[1:3]}".upper()

FONT_MAIN = "Rounded Mplus 1c ExtraBold"      # assets/fonts (SIL OFL)。無い環境では libass が代替フォントを使う
FONT_IMPACT = "Dela Gothic One"
SPEAKER_COLORS = ["#FFE14D", "#5CE1FF", "#FF8FB1", "#9CFF7A"]   # 掛け合い: 話者ごとの縁取り色

def caption_mode(sc: dict, idx: int, mode: str = "mix") -> str:
    """画面ごとの見せ方。mix: 冒頭=インパクト / 感嘆=インパクト / 疑問=ポップ / それ以外は文ごとにカラオケとポップを交互。"""
    if mode != "mix": return mode
    if idx == 0: return "impact"
    t = sc.get("sentence") or sc["text"]
    if re.search(r"[！!]$", t.strip()) and len(t) <= 22: return "impact"
    if re.search(r"[？?]", t): return "pop"
    return "karaoke" if sc.get("si", 0) % 2 == 0 else "pop"

def to_ass(screens: list[dict], preset: str = "pop", emphasis: list[str] | None = None, width: int = 1080, height: int = 1920,
           highlight: str | None = None, size: int | None = None, mode: str = "mix", accent: str | None = None, speakers: dict | None = None,
           center_free: bool = True) -> str:
    """字幕ASS。見せ方は画面ごとに karaoke(読み上げ位置で色が変わる) / pop(文節が読まれる瞬間に弾んで出る) / impact(画面中央に大きく) / plain を切り替える。
    文字は丸ゴシック極太+二重縁取り(外側=アクセント色、内側=黒)で、テロップらしい見た目にする。"""
    st = PRESETS.get(preset, PRESETS["pop"]); sz = size or st["size"]
    hi = _bgr(highlight) if highlight and re.fullmatch(r"#[0-9a-fA-F]{6}", highlight) else st["hi"]
    acc = _bgr(accent) if accent and re.fullmatch(r"#[0-9a-fA-F]{6}", accent) else hi
    base, emc = st["base"], st["emph"]; font = FONT_MAIN if preset != "doc" else st["font"]
    margin_v = int(height * 0.22); y = height - margin_v; cx = width // 2
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {width}\nPlayResY: {height}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            f"Style: Default,{font},{sz},{hi},{base},&H00101010,&H96000000,0,0,0,0,100,100,1,0,1,7,0,2,90,90,{margin_v},1\n"
            f"Style: Back,{font},{sz},{acc},{acc},{acc},&H64000000,0,0,0,0,100,100,1,0,1,15,6,2,90,90,{margin_v},1\n"
            f"Style: Impact,{FONT_IMPACT},{int(sz * 1.35)},{base},{base},&H00101010,&H96000000,0,0,0,0,100,100,2,0,1,10,0,5,70,70,0,1\n"
            f"Style: ImpactBack,{FONT_IMPACT},{int(sz * 1.35)},{acc},{acc},{acc},&H64000000,0,0,0,0,100,100,2,0,1,22,8,5,70,70,0,1\n"
            f"Style: Name,{font},{int(sz * 0.55)},&H00FFFFFF,&H00FFFFFF,&H00101010,&H00000000,0,0,0,0,100,100,1,0,3,10,0,2,90,90,{margin_v},1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    emp = sorted({e for e in (emphasis or []) if e}, key=len, reverse=True); sp_col = {}
    for i, k in enumerate(sorted({sc.get("speaker") for sc in screens if sc.get("speaker")})): sp_col[k] = _bgr(SPEAKER_COLORS[i % len(SPEAKER_COLORS)])
    ev = []
    for idx, sc in enumerate(screens):
        md = caption_mode(sc, idx, mode); s0, s1 = _ts(sc["start"]), _ts(sc["end"])
        flat = [p for ln in sc["lines"] for p, _, _ in ln]; full = "".join(flat); hit = [False] * len(full)
        for e in emp:
            for m in re.finditer(re.escape(e), full):
                for k in range(m.start(), m.end()): hit[k] = True
        emph_ph, pos = [], 0
        for p in flat: emph_ph.append(any(hit[pos:pos + len(p)])); pos += len(p)
        ring = sp_col.get(sc.get("speaker"), acc)
        if md == "impact":
            text = "\\N".join("".join(_strip_end(p) if (li == len(sc["lines"]) - 1 and j == len(ln) - 1) else p for j, (p, _, _) in enumerate(ln)) for li, ln in enumerate(sc["lines"]))
            longest = max(sum(len(p) for p, _, _ in ln) for ln in sc["lines"]); fs = min(int(sz * 1.35), int((width - 140) / max(longest, 1) * 0.95))
            # 画面中央が空いていれば中央に、キャラクターがいる動画では字幕帯の位置に大きく出す(キャラと重ねない)
            pos = f"\\an5\\pos({cx},{int(height * 0.46)})" if center_free else f"\\an2\\pos({cx},{y})"
            anim = f"{pos}\\fs{fs}\\frz-3\\fscx40\\fscy40\\t(0,140,\\fscx112\\fscy112)\\t(140,240,\\fscx100\\fscy100)\\t(240,300,\\frz-1)\\fad(0,120)"
            ev.append(f"Dialogue: 0,{s0},{s1},ImpactBack,,0,0,0,,{{{anim}\\3c{ring}&\\1c{ring}&}}{text}")
            ev.append(f"Dialogue: 1,{s0},{s1},Impact,,0,0,0,,{{{anim}}}{text}")
            continue
        longest = max(sum(len(p) for p, _, _ in ln) for ln in sc["lines"]); fs = min(sz, int((width - 180) / max(longest, 1) * 0.96))
        enter = f"\\an2\\move({cx},{y + 30},{cx},{y},0,160)\\fad(80,60)\\fs{fs}" if sc.get("first", True) else f"\\an2\\pos({cx},{y})\\fad(40,60)\\fs{fs}"
        fg, bg = [f"{{{enter}}}"], [f"{{{enter}\\3c{ring}&\\1c{ring}&\\2c{ring}&}}"]; t = sc["start"]; pi = 0
        for li, ln in enumerate(sc["lines"]):
            if li: fg.append("\\N"); bg.append("\\N")
            for j, (p, a, b) in enumerate(ln):
                shown = _strip_end(p) if (li == len(sc["lines"]) - 1 and j == len(ln) - 1) else p
                is_emph = emph_ph[pi]; pi += 1; off = max(int((a - sc["start"]) * 1000), 0)
                if md == "karaoke":
                    gap = int(round((a - t) * 100)); dur = max(int(round((b - a) * 100)), 1); t = a + dur / 100
                    k = (f"{{\\k{gap}}}" if gap > 0 else "")
                    if is_emph:
                        fg.append(f"{k}{{\\kf{dur}\\1c{emc}&\\t({off},{off + 110},\\fscx118\\fscy118)\\t({off + 110},{off + 240},\\fscx106\\fscy106)}}{shown}{{\\1c{hi}&\\fscx100\\fscy100}}")
                        bg.append(f"{k}{{\\kf{dur}\\t({off},{off + 110},\\fscx118\\fscy118)\\t({off + 110},{off + 240},\\fscx106\\fscy106)}}{shown}{{\\fscx100\\fscy100}}")
                    else: fg.append(f"{k}{{\\kf{dur}}}{shown}"); bg.append(f"{k}{{\\kf{dur}}}{shown}")
                else:   # pop / plain: 文節が読まれる瞬間に出る(popは弾む)。強調語は別色
                    col = f"\\1c{emc}&" if is_emph else f"\\1c{base}&"
                    if md == "pop":
                        a0 = f"\\alpha&HFF&\\t({off},{off + 1},\\alpha&H00&)\\fscx70\\fscy70\\t({off},{off + 120},\\fscx{116 if is_emph else 108}\\fscy{116 if is_emph else 108})\\t({off + 120},{off + 220},\\fscx100\\fscy100)"
                    else: a0 = ""
                    fg.append(f"{{{col}{a0}}}{shown}"); bg.append(f"{{{a0}}}{shown}")
        if md == "plain": fg[0] = fg[0].replace("\\fad(80,60)", "\\fad(160,80)")
        ev.append(f"Dialogue: 0,{s0},{s1},Back,,0,0,0,,{''.join(bg)}")
        ev.append(f"Dialogue: 1,{s0},{s1},Default,,0,0,0,,{''.join(fg)}")
        if sc.get("speaker") and sc.get("first") and speakers and speakers.get(sc["speaker"]):     # 掛け合い: 話者名タグ
            nl = len(sc["lines"]); ny = y - int(fs * 1.25 * nl) - 18
            ev.append(f"Dialogue: 2,{s0},{s1},Name,,0,0,0,,{{\\an2\\pos({cx},{ny})\\3c{ring}&\\4c{ring}&\\1c&H00101010&\\fad(80,60)}} {speakers[sc['speaker']]} ")
    return head + "\n".join(ev) + "\n"


def sfx_cues(screens: list[dict], emphasis: list[str] | None = None) -> dict:
    """効果音のきっかけ: 字幕が切り替わる瞬間(pop)と、強調語が読まれる瞬間(ding)。"""
    emp = [e for e in (emphasis or []) if e]; pops, dings, qs, ex, nums = [], [], [], [], []
    for sc in screens:
        pops.append(round(sc["start"], 3)); full = ""; marks = []
        for ln in sc["lines"]:
            for p, a, _ in ln: marks.append((len(full), a)); full += p
        for e in emp:
            i = full.find(e)
            if i >= 0: dings.append(round(max(a for k, a in marks if k <= i), 3))
        end = round(sc["lines"][-1][-1][2], 3)
        if re.search(r"[？?]", full): qs.append(end)                     # 疑問文の終わり: ピコン
        if re.search(r"[！!]", full): ex.append(end)                     # 感嘆: ドッ
        m = re.search(r"[0-9０-９]", full)
        if m: nums.append(round(max(a for k, a in marks if k <= m.start()), 3))   # 数字の登場: チャリン
    return {"pop": pops, "ding": sorted(set(dings)), "question": qs, "exclaim": ex, "number": sorted(set(nums))}
