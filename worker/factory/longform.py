"""横長の通常動画(8分以上・ショートにしない内容)と、その専用サムネイル。
- 台本は章(チャプター)に分けて作る: 章立て → 章ごとに既存の台本生成(まとめ風/ナレーション/掛け合い)→ つなげる
- 設定はショートとは別(genres.long_settings): 尺・口調・形式・本数など。未設定の項目はショートの設定を使う
- サムネイル: AIで16:9のイラストを作り、タイトル文字を乗せる。最初のタイトル画面の背景にも使う。AIが使えない時は None(呼び出し側で代替)"""
from __future__ import annotations
import base64, io, random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
from . import cards, scriptgen
from .errors import HoldForReview

DEFAULT = {"enabled": False, "long_per_month": 2, "compilations_per_month": 1, "long_compilation": True, "min_sec": 480, "max_sec": 660, "ai_thumbnail": True, "post_times": ["20:00"]}

def settings(genre: dict) -> dict:
    return {**DEFAULT, **(genre.get("long_settings") or {})}

def genre_view(genre: dict) -> dict:
    """通常動画用のジャンル設定(長尺用の設定で上書きしたもの)。"""
    ls = settings(genre); st = {**(genre.get("style") or {}), **(ls.get("style") or {})}
    return {**genre, "style": st, "tone": ls.get("tone") or genre.get("tone"), "audience": ls.get("audience") or genre.get("audience"), "long": ls}

# ------------------------------------------------------------------ 台本(章立て)
def generate(llm, db, topic: dict, genre: dict, target_sec: int, material: str, sources: list[dict], structure: str, character=None, cast=None, feedback: str = "", relation=None) -> dict:
    n = min(max(round(target_sec / 110), 4), 8); per = max(int(target_sec / n), 45)
    thread = (genre.get("style") or {}).get("format") == "thread"
    o, _ = llm.json(f"""YouTubeの横長動画(約{target_sec // 60}分)の構成を考えてください。ショートではなく、じっくり見ごたえのある内容にします。
テーマ: {topic['title']} / 切り口: {topic.get('angle','')} / ジャンル: {genre['name']} / 形式: {'2chまとめ風のスレッド' if thread else '解説'}
{n}個の章に分け、章ごとに違う見どころ(導入→掘り下げ→意外な事実→盛り上がり→締め)を作る。同じ話を繰り返さない。{__import__("factory.lang", fromlist=["instruction"]).instruction(__import__("factory.lang", fromlist=["of"]).of(genre))}
【調査資料(これ以外の事実を足さない)】{(material or '')[:2500]}
タイトルは YouTube の横長動画で実際にクリックされる言い方(40字以内、結論は伏せる。誇張・嘘は禁止){'。【悲報】【朗報】などで始める' if thread else ''}。
出力JSON: {{"title":"","title_emphasis":"タイトルの中で一番目立たせたい語(タイトルに含まれる文字列そのまま)","thread_title":"","chapters":[{{"title":"章の見出し(15字以内)","point":"この章で扱う内容"}}]}}""", temperature=0.8)
    o = o if isinstance(o, dict) else {}
    chs = [{**c, "title": scriptgen._txt(c.get("title"))[:30], "point": scriptgen._txt(c.get("point"))} for c in (o.get("chapters") or []) if isinstance(c, dict) and c.get("title")][:n] or [{"title": topic["title"], "point": topic.get("angle", "")}]
    outline = " / ".join(f"第{i + 1}章「{c['title']}」" for i, c in enumerate(chs))
    def one(i: int, c: dict):
        t = {**topic, "title": f"{topic['title']}({c['title']})", "angle": c.get("point") or topic.get("angle", "")}
        fb = (f"これは全{len(chs)}章の動画の第{i + 1}章「{c['title']}」です。全体の章立て: {outline}。この章の内容だけを書き、他の章の話はしない。"
              + ("最初の章なので、話題の提示から始める。" if i == 0 else f"前の章「{chs[i - 1]['title']}」からの続きとして、つなぎの一言から自然に入る。")
              + ("この章が最後なので、動画全体の締めにする。" if i == len(chs) - 1 else "この章では動画全体を締めない。")
              + (f" {feedback}" if feedback else ""))
        return scriptgen.generate(llm, db, t, genre, per, material, sources, structure, tries=3, character=character, cast=cast, feedback=fb, relation=relation, polish=False)
    from concurrent.futures import ThreadPoolExecutor                   # 章は同時に3つずつ作る(1章ずつ待たない)
    with ThreadPoolExecutor(max_workers=3) as ex: futs = [ex.submit(one, i, c) for i, c in enumerate(chs)]
    parts, chapters, skipped = [], [], []
    for c, fu in zip(chs, futs):
        try: s = fu.result()
        except HoldForReview as e:                                   # 1章だけ品質条件を満たせない時は、その章を飛ばして続ける
            skipped.append(f"{c['title']}: {e.reason}"); continue
        except Exception as e:                                       # AIの一時的な不調(JSON崩れ・枠切れ)も、その章だけ飛ばして続ける
            if "quota" in str(e).lower(): raise
            skipped.append(f"{c['title']}: {type(e).__name__}"); continue
        chapters.append({"title": c["title"], "scene": sum(len(p["scenes"]) for p in parts)}); parts.append(s)
    if len(parts) < min(3, len(chs)) or (len(parts) < 3 and sum(len(p["scenes"]) for p in parts) < 10): raise HoldForReview("通常動画の章を十分に作れませんでした", {"skipped": skipped})
    scenes = [sc for p in parts for sc in p["scenes"]]
    if thread:                                                      # まとめ風: レス番号を通しに、スレタイを1つに、ビュー番号も通しに
        tt = o.get("thread_title") or parts[0].get("thread_title") or topic["title"]; no = 0; vo = 0
        for p in parts:
            vmax = -1
            for sc in p["scenes"]:
                os = sc.get("on_screen") or {}; os["thread_title"] = tt
                if os.get("post"): no += 1; os["post"]["no"] = no
                for k in ("view", "chara_view"):
                    if k in os: os[k] = int(os[k]) + vo; vmax = max(vmax, os[k])
            vo = vmax + 1
    out = {**parts[0], "title": (scriptgen._txt(o.get("title")) or parts[0]["title"])[:100], "title_emphasis": o.get("title_emphasis") if o.get("title") else parts[0].get("title_emphasis"), "scenes": scenes, "narration": "".join(x.get("narration", "") for x in scenes),
           "hashtags": list(dict.fromkeys(h for p in parts for h in (p.get("hashtags") or [])))[:8], "facts": [f for p in parts for f in (p.get("facts") or [])],
           "chapters": chapters, "format": "thread" if thread else parts[0].get("format")}
    if scenes: scenes[0]["chapters"] = chapters                   # 章の位置(概要欄のチャプター用)を台本に残す
    return out

# ------------------------------------------------------------------ サムネイル(AIイラスト)
THUMB_PROMPT = ("Create a vivid, eye-catching YouTube thumbnail illustration in a polished Japanese anime/illustration style, 16:9 landscape. Topic: {topic}. "
                "Dramatic composition, strong contrast, expressive characters or objects that tell the story at a glance, rich lighting, detailed background. "
                "Leave the left 55% of the image slightly calmer so large title text can be placed there. Absolutely no text, letters, logos, watermarks or UI.")

def illustration(ctx, genre: dict, theme: str, dest: Path) -> Path | None:
    """16:9のイラストをAIで1枚作る(予算内のみ)。失敗したら None。"""
    if not settings(genre).get("ai_thumbnail", True): return None
    key = ctx.env.gemini_paid_key or ctx.env.gemini_key
    if not key: return None
    from . import budget
    from .character import vision
    from .http import Http
    cfg = ctx.db.setting("ai_image"); cost = float(cfg.get("usd_per_image", 0.04))
    try: m, cat = budget.reserve(ctx.db, cost, "regen", allow_reserve_fund=True)
    except Exception: return None
    http = Http(); used = 0.0
    try:
        for model in vision.image_candidates(key, cfg.get("model") or "", http)[:3]:
            try:
                r = http.json("POST", vision.API.format(model=model), params={"key": key}, service="gemini-image", timeout=180,
                              json={"contents": [{"parts": [{"text": THUMB_PROMPT.format(topic=theme)}]}], "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "16:9"}}})
            except Exception: continue
            for p in r.get("candidates", [{}])[0].get("content", {}).get("parts", []):
                d = p.get("inlineData") or p.get("inline_data")
                if d and d.get("data"):
                    used = cost; im = Image.open(io.BytesIO(base64.b64decode(d["data"]))).convert("RGB")
                    budget.log_usage(ctx.db, kind="image", model=model, units=1, cost_usd=cost, category=cat)
                    dest.parent.mkdir(parents=True, exist_ok=True); _cover(im, (1920, 1080)).save(dest, quality=92); return dest
        return None
    finally:
        if used: budget.commit(ctx.db, m, cat, cost, used)
        else: budget.release(ctx.db, m, cat, cost)

def _cover(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    r = max(size[0] / im.width, size[1] / im.height); im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
    x, y = (im.width - size[0]) // 2, (im.height - size[1]) // 2; return im.crop((x, y, x + size[0], y + size[1]))

def compose_thumb(ill: Path, title: str, style: dict, dest: Path, size=(1280, 720)) -> Path:
    """イラスト + 大きなタイトル文字(縁取り)。左側に寄せて、右の絵を見せる。"""
    W, H = size; img = _cover(Image.open(ill).convert("RGB"), size).convert("RGBA"); acc = cards.hex_rgb(style.get("accent", "#ffcc33"))
    shade = Image.new("RGBA", size, (0, 0, 0, 0)); sd = ImageDraw.Draw(shade)
    for x in range(int(W * 0.62)): sd.line([(x, 0), (x, H)], fill=(0, 0, 0, int(170 * (1 - x / (W * 0.62)) ** 1.3)))
    img.alpha_composite(shade); d = ImageDraw.Draw(img)
    lines, f = cards.fit_lines(d, title, int(H * 0.14), int(W * 0.58), kind="impact", max_lines=3, min_size=int(H * 0.07))
    y = (H - len(lines) * f.size * 1.2) / 2
    for i, l in enumerate(lines):
        cards.headline(d, (int(W * 0.04), y + i * f.size * 1.2), l, f, anchor="la", fill=(255, 255, 255, 255) if i % 2 == 0 else acc + (255,))
    dest.parent.mkdir(parents=True, exist_ok=True); img.convert("RGB").save(dest, quality=90); return dest

def thumbnail(ctx, genre: dict, title: str, theme: str, dest: Path, ill: Path | None = None) -> Path | None:
    ill = ill or illustration(ctx, genre, theme, dest.with_name("illustration.jpg"))
    return compose_thumb(ill, title, (genre.get("style") or {}), dest) if ill else None

def title_screen(ill: Path, title: str, style: dict, dest: Path) -> Path:
    """横長の最初のタイトル画面: イラストを背景に、タイトルを大きく(サムネと同じ絵)。"""
    return compose_thumb(ill, title, style, dest, size=(cards.W, cards.H))
