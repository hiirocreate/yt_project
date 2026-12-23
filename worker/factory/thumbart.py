"""サムネイル用のAIイラスト。
登録キャラ(参照画像)をそのまま使い、表情・ポーズ・背景を内容に合わせて新しく描かせる(素材の表情差分に縛られない)。
描けたら別のAI(無料キー)で「同じキャラか・文字が入っていないか・顔が見切れていないか」を確認し、だめなら1回だけ描き直す。
予算が無い・失敗した時は None(従来の合成サムネにフォールバック)。"""
from __future__ import annotations
import base64, io, json, re
from pathlib import Path
from PIL import Image, ImageStat

MOOD_LOOK = {"funny": "bright comedic manga energy, bold saturated colors, sunburst and speed lines",
             "thread": "loud internet-meme energy, bold saturated colors, comic impact effects",
             "info": "clean, curious and exciting, cool blue/teal accents, sharp lighting",
             "emotional": "warm cinematic light, soft bokeh, sentimental atmosphere",
             "horror": "dark eerie Japanese urban-legend horror: night, moonlight through clouds, fog or rain, wet reflective surfaces, deep blue-purple shadows with eerie red light sources"}
COMPOSE = {"horror": ("Composition like a top-performing horror / urban-legend YouTube thumbnail: a richly detailed, cinematic, full-bleed background of the story's actual location "
                      "(for example a deserted rural train station at night in the rain, a tunnel, an abandoned house), with a strong focal point that hints at the mystery "
                      "(a distant red-lit train, a glowing window, a silhouette, a red torii) and leading lines toward it. "
                      "The character(s) stand in the foreground, cute but scared or uneasy (wide eyes, sweat drop, hands near the face), lit by a red rim light, "
                      "with a thin glowing red outline so they pop from the dark background. Red mist at the bottom edge."),
           "_": ("Composition like a top-performing YouTube thumbnail: a richly detailed, cinematic, full-bleed background that shows the story's actual place or key object, "
                 "with a clear focal point and depth. The character(s) in the foreground with big readable expressions and a thin bright outline so they pop from the background.")}
EXPR_EN = {"neutral": "calm", "smile": "big happy smile", "surprise": "shocked, wide eyes and open mouth", "confused": "confused, puzzled",
           "serious": "serious, determined", "sad": "sad", "angry": "angry, furious", "cry": "crying with tears", "depressed": "gloomy, depressed",
           "panic": "panicking, sweating", "smug": "smug grin", "mock": "teasing, mocking grin"}

PROMPT = ("Create a high-impact YouTube thumbnail illustration ({aspect}). The reference image(s) show the channel's character(s){names}. "
          "Draw EXACTLY the same character(s): keep the face, hair style and color, eye color, outfit and art style identical to the references "
          "— only the pose, expression and camera angle change. Do not add other people.\n"
          "Main character: {expr} expression, {pose}.{second}\n"
          "Background scene: {scene}. The video is about: {topic}.\n"
          "{compose}\nLook: {look}. Dynamic composition, dramatic lighting, strong contrast, depth, crisp clean line art, professional thumbnail quality.\n"
          "Placement: the character(s) large on the {side}, faces and hands fully inside the frame (never cropped at the top or sides). "
          "Keep the {free} visually simpler (background only) so big title text can be placed there later.\n"
          "Absolutely NO text, letters, numbers, captions, speech bubbles, logos or watermarks anywhere.")

VERIFY = ("1枚目以降が登録キャラの参照画像、最後の1枚が生成されたサムネイル用イラストです。JSONのみで答えてください: "
          '{"same_character": 参照と同じキャラ(髪型・髪色・服・顔立ち)か true/false, "has_text": 文字や数字・吹き出しが描かれているか true/false, '
          '"face_cropped": キャラの顔が画面の端で切れているか true/false}')

SHOTS = {   # キャラの描き方(毎回同じにしない)
    "scene": "",
    "immersive": ("Shot type: IMMERSIVE cinematic action shot — the character(s) are physically inside the scene and interacting with it "
                  "(running, looking back over the shoulder at the threat, holding a flashlight or phone, reaching out), dynamic low or dutch camera angle, "
                  "motion and particles (rain, sparks, petals, dust) in front of the character for depth, richer semi-realistic rendering of light and materials "
                  "while keeping the character design recognisable."),
    "closeup": ("Shot type: DRAMATIC CLOSE-UP — the main character from the chest up, large in the frame, intense expression, hands near the face, "
                "the key scene visible behind with shallow depth of field, strong rim light."),
}
SHOT_JA = {"scene": "場面全体", "immersive": "臨場感(場面の中で動く)", "closeup": "表情のアップ"}

def pick_shot(seed: str, recent: list[str] | None = None, hint: str | None = None) -> str:
    import random
    if hint in SHOTS: return hint
    pool = [k for k in SHOTS if k not in (recent or [])[:1]] or list(SHOTS)
    return random.Random(f"shot:{seed}").choice(pool)

def enabled(genre: dict, long: bool) -> bool:
    st = genre.get("style") or {}
    if st.get("ai_thumb") is False: return False
    if long:
        from . import longform
        return bool(longform.settings(genre).get("ai_thumbnail", True))
    return True

def _parts(refs: list[Image.Image]) -> list[dict]:
    from .character import vision
    return [{"inlineData": {"mimeType": "image/png", "data": vision._png_b64(r, 768)[0]}} for r in refs]

def prompt(p: dict, mood: str, thumb: dict, n_chars: int, land: bool, names: list[str], flip: bool = False, shot: str = "scene") -> str:
    t = thumb or {}; topic = (p.get("topic") or {}).get("theme") or p.get("title") or ""
    second = ""
    if n_chars >= 2: second = f"\nSecond character: {EXPR_EN.get(t.get('expr_b'), 'surprised')} reaction, {t.get('pose_b') or 'reacting to the main character'}, slightly behind and smaller."
    return PROMPT.format(aspect="16:9 landscape" if land else "9:16 vertical", names=f" ({', '.join(names)})" if names else "",
                         expr=EXPR_EN.get(t.get("expr"), "expressive"), pose=t.get("pose") or "a dynamic pose that fits the topic (pointing, leaning in, or reacting)",
                         second=second, scene=t.get("scene") or f"a detailed, dramatic scene that shows the topic \"{topic}\" at a glance",
                         topic=topic, look=MOOD_LOOK.get(mood, MOOD_LOOK["info"]), compose=COMPOSE.get(mood, COMPOSE["_"]),
                         side=("left half" if flip else "right half") if land else ("upper 60%" if flip else "lower 63%"),
                         free=("right half" if flip else "left half") if land else ("lower 35%" if flip else "upper 34%")) + (("\n" + SHOTS[shot]) if SHOTS.get(shot) else "")

def _ok_image(im: Image.Image) -> bool:
    st = ImageStat.Stat(im.convert("L").resize((64, 64))); return st.stddev[0] >= 18 and 15 <= st.mean[0] <= 245

def verify(ctx, refs: list[Image.Image], art: Image.Image) -> dict | None:
    """生成イラストの確認(無料キーのFlash)。確認できない時は None(=合否を付けない)。"""
    from .character import vision
    from .http import Http
    keys = [k for k in (ctx.env.gemini_key, ctx.env.gemini_paid_key) if k]
    if not keys: return None
    http = Http()
    for m in vision.vision_candidates(keys[:1], [], http)[:2]:
        try:
            r = http.json("POST", vision.API.format(model=m), params={"key": keys[0]}, service="gemini-vision", timeout=90, retries=1,
                          json={"contents": [{"parts": [*_parts(refs), *_parts([art]), {"text": VERIFY}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}})
            txt = "".join(x.get("text", "") for x in r.get("candidates", [{}])[0].get("content", {}).get("parts", []))
            v = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
            return {"same_character": bool(v.get("same_character", True)), "has_text": bool(v.get("has_text")), "face_cropped": bool(v.get("face_cropped"))}
        except Exception: continue
    return None

def make(ctx, genre: dict, p: dict, mood: str, thumb: dict | None, refs: list[Image.Image], size: tuple[int, int], dest: Path,
         names: list[str] | None = None, long: bool = False, variant: str = "classic", shot: str = "scene") -> tuple[Path | None, dict]:
    """戻り値: (画像パス or None, 記録用メタ)。"""
    meta: dict = {"ai": False}
    refs = [r for r in refs if r is not None][:2]
    if not refs or not enabled(genre, long): return None, meta
    key = ctx.env.gemini_paid_key or ctx.env.gemini_key
    if not key: return None, meta
    from . import budget
    from .character import vision
    from .http import Http
    cfg = ctx.db.setting("ai_image"); cost = float(cfg.get("usd_per_image", 0.04)); land = size[0] >= size[1]
    text = prompt(p, mood, thumb or {}, len(refs), land, names or [], flip=variant == "flip", shot=shot); meta["shot"] = shot
    http = Http(); models = vision.image_candidates(key, cfg.get("model") or "", http)[:3]
    for attempt in range(2):                                                    # 確認で不合格なら1回だけ描き直す
        try: m, cat = budget.reserve(ctx.db, cost, "regen", allow_reserve_fund=True)
        except Exception: meta["skip"] = "AI予算なし"; return None, meta
        used = 0.0; im = None
        try:
            for model in models:
                try:
                    r = http.json("POST", vision.API.format(model=model), params={"key": key}, service="gemini-image", timeout=180,
                                  json={"contents": [{"parts": [*_parts(refs), {"text": text + ("" if not attempt else "\nIMPORTANT: match the reference character exactly, keep the whole face inside the frame, and draw no text at all.")}]}],
                                        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "16:9" if land else "9:16"}}})
                except Exception as e: meta.setdefault("errors", []).append(f"{model}: {str(e)[:160]}"); continue        # 作れなかった理由を記録
                for part in r.get("candidates", [{}])[0].get("content", {}).get("parts", []):
                    d = part.get("inlineData") or part.get("inline_data")
                    if d and d.get("data"):
                        used = cost; im = Image.open(io.BytesIO(base64.b64decode(d["data"]))).convert("RGB")
                        budget.log_usage(ctx.db, kind="image", model=model, units=1, cost_usd=cost, category=cat); meta["model"] = model; break
                if im is not None: break
        finally:
            if used: budget.commit(ctx.db, m, cat, cost, used)
            else: budget.release(ctx.db, m, cat, cost)
        if im is None: return None, meta
        if not _ok_image(im): meta["rejected"] = "画像が単調/真っ黒"; continue
        v = verify(ctx, refs, im); meta["verify"] = v
        if v and (not v["same_character"] or v["has_text"] or v["face_cropped"]): meta["rejected"] = v; continue
        dest.parent.mkdir(parents=True, exist_ok=True); im.save(dest, quality=93); meta.update({"ai": True, "tries": attempt + 1}); meta.pop("rejected", None)
        return dest, meta
    return None, meta

# ------------------------------------------------------------------ 文字まで含めたサムネ全体をAIに描かせる(最上位の画像AI)
TYPO = {   # 参考サムネの分析(docs/thumbnail-text-recipes.md)を、画像AIへの文字デザインの指示にしたもの
    "blood": "flat blood-red (#D61C1C) heavy brush-style Japanese lettering, no outline, subtle dark grunge texture inside the letters, many thin blood drips running down from the bottom of the strokes with teardrop tips",
    "claw": "massive pure-white extra-bold gothic (sans-serif) lettering with NO outline and a soft dark shadow; on the last character only, three diagonal jagged claw-slash cuts filled with solid red with thin black edges, staying inside the letter",
    "grunge": "heavy brush-mincho (serif) lettering in off-white with subtle dark cracks and specks, the key word in bright red and slightly larger, tight letter spacing, a red smoky haze behind the text",
    "metal": "dull brushed-steel lettering with beveled edges and subtle scratches, the key word in rusty red metal",
    "toxic": "toxic slime-green extra-bold lettering with short dripping slime, a green haze behind",
    "deep": "deep navy-to-light-blue gradient extra-bold lettering with a soft glow, like light under water",
    "gloss_black": "glossy black extra-bold lettering with a thin red rim",
    "default": "extra-bold white gothic lettering with a thin dark outline and soft shadow; the key word much larger in yellow with a red outline",
}

FULL = ("Create a finished, top-performing YouTube thumbnail ({aspect}) in the style of popular Japanese horror / variety channels.\n"
        "{base}\n\n"
        "TEXT (render EXACTLY these characters, no other text anywhere):\n"
        "- Main text: \"{text}\"{em}\n{sub}"
        "Typography: {typo}. Slightly vertically stretched letters, strong size contrast (jump rate): the key word biggest, small particles/brackets smaller. "
        "Every character must stay crisp, fully legible and correctly written — never squash, blur, merge or invent characters. "
        "{censor}"
        "Text placement: {place}. Text large: the main line spans about {span} of the width.")

def full_prompt(p: dict, mood: str, thumb: dict, n_chars: int, land: bool, names: list[str], text: str, sub: str | None, em: str | None, fx: str,
                flip: bool = False, shot: str = "scene", censor: list[str] | None = None) -> str:
    base = prompt(p, mood, thumb, n_chars, land, names, flip=flip, shot=shot).replace("Absolutely NO text, letters, numbers, captions, speech bubbles, logos or watermarks anywhere.", "")
    cz = [c for c in (censor or []) if c and c in text]
    return FULL.format(aspect="16:9 landscape" if land else "9:16 vertical", base=base, text=text,
                       em=f" (key word: \"{em}\")" if em and em in text else "",
                       sub=f"- Subtitle below it, smaller (about 60%): \"{sub}\", white bold serif with a red glow, flanked left and right by thin red lines that fade outward\n" if sub else "",
                       typo=TYPO.get(fx, TYPO["default"]),
                       censor=(f"Censor the character(s) {', '.join(repr(c) for c in cz)} by scribbling over them with a thick black permanent marker so they cannot be read (the rest stays readable). " if cz else ""),
                       place=("right side" if flip else "upper-left area") if land else ("lower part" if flip else "upper part"), span="55%" if land else "90%")

READ = ('この画像に描かれている文字をすべて、見えるとおり正確に書き出してください(塗りつぶされて読めない字は書かない)。'
        'JSONのみ: {"text": ["行ごとの文字列"], "same_character": 参照画像と同じキャラか true/false, "face_cropped": キャラの顔が端で切れているか true/false}')

def _norm(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKC", t or "").upper()
    return "".join(c for c in t if c.isalnum())

def check_text(read: list[str], text: str, sub: str | None, censor: list[str]) -> tuple[bool, str]:
    """AIが描いた文字が指定どおりか。伏字の字は読めないこと。余計な文字はほぼ無いこと。"""
    got = _norm("".join(read)); want = text
    for c in censor or []:
        if c in want: want = want.replace(c, "")
    w1, w2 = _norm(want), _norm(sub or "")
    if w1 and w1 not in got.replace(w2, "", 1) and w1 not in got: return False, f"本題の文字が違う: {''.join(read)[:40]}"
    if w2 and w2 not in got: return False, f"副題の文字が違う: {''.join(read)[:40]}"
    for c in censor or []:
        if c in text and _norm(c) and _norm(c) in got: return False, "伏字の字が読めてしまう"
    extra = len(got) - len(w1) - len(w2)
    if extra > 3: return False, f"余計な文字がある: {''.join(read)[:40]}"
    return True, ""

def best_models(key: str, preferred: str, http) -> list[str]:
    """連携先(Gemini)で最も画像生成が得意なモデルから順に: Pro > Flash、新しい版ほど先。"""
    from .character import vision
    found = [n for n in vision.list_models(key, http) if "image" in n and "gemini" in n]
    found.sort(key=lambda n: ("pro" not in n, "lite" in n, -vision._ver(n), "preview" in n))
    return [m for m in dict.fromkeys([preferred, *found]) if m]

def read_back(ctx, refs, im) -> dict | None:
    from .character import vision
    from .http import Http
    keys = [k for k in (ctx.env.gemini_key, ctx.env.gemini_paid_key) if k]
    if not keys: return None
    http = Http()
    for m in vision.vision_candidates(keys[:1], [], http)[:2]:
        try:
            r = http.json("POST", vision.API.format(model=m), params={"key": keys[0]}, service="gemini-vision", timeout=90, retries=1,
                          json={"contents": [{"parts": [*_parts(refs), *_parts([im]), {"text": READ}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}})
            txt = "".join(x.get("text", "") for x in r.get("candidates", [{}])[0].get("content", {}).get("parts", []))
            v = json.loads(re.search(r"\{.*\}", txt, re.S).group(0)); v["text"] = [str(x) for x in (v.get("text") or [])]; return v
        except Exception: continue
    return None

def make_full(ctx, genre: dict, p: dict, mood: str, thumb: dict | None, refs: list[Image.Image], size: tuple[int, int], dest: Path, text: str,
              sub: str | None = None, em: str | None = None, fx: str = "default", names: list[str] | None = None, long: bool = False,
              variant: str = "classic", shot: str = "scene", censor: list[str] | None = None) -> tuple[Path | None, dict]:
    """文字まで含めて完成サムネを描かせる。文字を読み取って一字一句確認し、違えば1回だけ描き直す。だめなら None(従来の合成へ)。"""
    meta: dict = {"ai_full": False}
    refs = [r for r in refs if r is not None][:2]
    if not refs or not text or not enabled(genre, long) or (genre.get("style") or {}).get("ai_thumb_text") is False: return None, meta
    key = ctx.env.gemini_paid_key or ctx.env.gemini_key
    if not key: return None, meta
    from . import budget
    from .character import vision
    from .http import Http
    cfg = ctx.db.setting("ai_image"); cost = float(cfg.get("usd_per_image_best", 0.14)); land = size[0] >= size[1]; http = Http()
    models = best_models(key, cfg.get("best_model") or "", http)[:3]; cz = [c for c in (censor or []) if c in text]
    pr = full_prompt(p, mood, thumb or {}, len(refs), land, names or [], text, sub, em, fx, flip=variant == "flip", shot=shot, censor=cz); meta["shot"] = shot
    for attempt in range(2):
        try: mo, cat = budget.reserve(ctx.db, cost, "regen", allow_reserve_fund=True)
        except Exception: meta["skip"] = "AI予算なし"; return None, meta
        used = 0.0; im = None
        try:
            for model in models:
                try:
                    r = http.json("POST", vision.API.format(model=model), params={"key": key}, service="gemini-image", timeout=240,
                                  json={"contents": [{"parts": [*_parts(refs), {"text": pr + ("" if not attempt else f"\nIMPORTANT: the text must read exactly \"{text}\"" + (f" and \"{sub}\"" if sub else "") + ", character by character.")}]}],
                                        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "16:9" if land else "9:16"}}})
                except Exception as e: meta.setdefault("errors", []).append(f"{model}: {str(e)[:160]}"); continue        # 作れなかった理由を記録
                for part in r.get("candidates", [{}])[0].get("content", {}).get("parts", []):
                    d = part.get("inlineData") or part.get("inline_data")
                    if d and d.get("data"):
                        used = cost; im = Image.open(io.BytesIO(base64.b64decode(d["data"]))).convert("RGB")
                        budget.log_usage(ctx.db, kind="image", model=model, units=1, cost_usd=cost, category=cat); meta["model"] = model; break
                if im is not None: break
        finally:
            if used: budget.commit(ctx.db, mo, cat, cost, used)
            else: budget.release(ctx.db, mo, cat, cost)
        if im is None: return None, meta
        if not _ok_image(im): meta["rejected"] = "画像が単調/真っ黒"; continue
        v = read_back(ctx, refs, im); meta["read"] = v
        if v is None: meta["rejected"] = "文字を確認できない"; continue                 # 確認できないものは使わない(誤字のサムネを出さない)
        ok, why = check_text(v.get("text") or [], text, sub, cz)
        if not ok or v.get("same_character") is False or v.get("face_cropped"): meta["rejected"] = why or "キャラ違い/顔が切れている"; continue
        from .thumbstyle import _cover
        dest.parent.mkdir(parents=True, exist_ok=True); _cover(im, size).save(dest, quality=93)
        meta.update({"ai_full": True, "tries": attempt + 1}); meta.pop("rejected", None); return dest, meta
    return None, meta


# ------------------------------------------------------------------ 予備: 無料の画像生成で背景絵だけ作る(Gemini の画像生成が使えない時)
FREE_BG = ("{scene}. {look}. Cinematic wide establishing shot, rich detail, dramatic lighting, depth, atmospheric, high quality anime background art, "
           "the {free} of the frame is simpler and darker for big title text. No people, no characters, no text, no letters, no watermark.")

def free_background(ctx, p: dict, mood: str, thumb: dict | None, size: tuple[int, int], dest: Path, variant: str = "classic") -> tuple[Path | None, dict]:
    """Pollinations(無料・キー不要。キーがあれば制限なし)で場面の背景絵を作る。キャラは登録画像を上に重ねるので描かせない。
    無料は「45秒に1枚」の制限があるので、断られたら1回だけ待ってから再試行する。"""
    import os, time, urllib.parse
    from .http import Http
    meta: dict = {"free_bg": False}
    if (ctx.db.setting("ai_image") or {}).get("free_fallback") is False: return None, meta
    t = thumb or {}; land = size[0] >= size[1]; topic = (p.get("topic") or {}).get("theme") or p.get("title") or ""
    flip = variant == "flip"
    prompt = FREE_BG.format(scene=t.get("scene") or f"a scene that shows the story of \"{topic}\" at a glance", look=MOOD_LOOK.get(mood, MOOD_LOOK["info"]),
                            free=("right half" if flip else "left half") if land else ("bottom" if flip else "top third"))
    w, h = (1280, 720) if land else (720, 1280)
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:900]) + f"?width={w}&height={h}&nologo=true&model=flux&seed={abs(hash(p.get('id'))) % 100000}"
    key = os.environ.get("POLLINATIONS_API_KEY", ""); headers = {"Authorization": f"Bearer {key}"} if key else {}
    http = Http()
    for attempt in range(2):
        try:
            r = http.request("GET", url, headers=headers, service="pollinations", timeout=150, retries=1, ok=(200, 402, 429))
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
                im = Image.open(io.BytesIO(r.content)).convert("RGB")
                if not _ok_image(im): meta["rejected"] = "画像が単調"; return None, meta
                from .thumbstyle import _cover
                dest.parent.mkdir(parents=True, exist_ok=True); _cover(im, size).save(dest, quality=92); meta.update({"free_bg": True, "provider": "pollinations"}); return dest, meta
            meta.setdefault("errors", []).append(f"pollinations {r.status_code}: {r.text[:160]}")
            if r.status_code in (402, 429) and attempt == 0: time.sleep(48); continue      # 無料の間隔制限: 待って1回だけ再試行
            return None, meta
        except Exception as e:
            meta.setdefault("errors", []).append(f"pollinations: {str(e)[:160]}"); return None, meta
    return None, meta
