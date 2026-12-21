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
                         side=("left half" if flip else "right half") if land else ("upper half" if flip else "lower half"),
                         free=("right half" if flip else "left half") if land else ("lower 45%" if flip else "upper 45%")) + (("\n" + SHOTS[shot]) if SHOTS.get(shot) else "")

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
                except Exception: continue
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
