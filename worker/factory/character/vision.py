"""AIによるキャラ画像の理解と差分生成(Gemini)。
- detect(): 画像から「キャラクター本人の顔・両目・口」の位置を取得(頭の上のお面・帽子・マスコット等は除外)。無料キーで可。
- make_variants(): 基本イラスト1枚から、口形・目閉じ・表情の差分を画像編集AIで生成(顔の中だけを変え、構図は変えない)。有料キー・AI予算を使用。
どちらも失敗したら空を返し、従来の推定・合成にフォールバックする(モデル化は止めない)。"""
from __future__ import annotations
import base64, io, json, re
from PIL import Image
from ..http import Http
from .. import budget

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

def _png_b64(img: Image.Image, max_side: int = 1024) -> tuple[str, float]:
    im = img.convert("RGBA"); k = min(1.0, max_side / max(im.size))
    if k < 1: im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    bg = Image.new("RGB", im.size, (255, 255, 255)); bg.paste(im, mask=im.getchannel("A"))
    buf = io.BytesIO(); bg.save(buf, "PNG"); return base64.b64encode(buf.getvalue()).decode(), k

DETECT_PROMPT = ("このイラストのキャラクター本人の顔の位置を調べてください。頭の上や体に付いているお面・帽子・マスコット・動物・アクセサリーの目や顔は対象外です。"
                 "キャラクター本人の『顔全体(髪を除く、輪郭の内側)』『左目』『右目』『口』の矩形を box_2d=[ymin,xmin,ymax,xmax](0〜1000に正規化)で返してください。"
                 '口が線だけの場合も、その線を囲む矩形にしてください。JSONのみ: {"face":[..],"left_eye":[..],"right_eye":[..],"mouth":[..]}')

def _box(v, w: int, h: int) -> tuple[int, int, int, int] | None:
    if not (isinstance(v, list) and len(v) == 4 and all(isinstance(x, (int, float)) for x in v)): return None
    y0, x0, y1, x1 = [max(0.0, min(1000.0, float(x))) for x in v]
    if x1 - x0 < 2 or y1 - y0 < 2: return None
    return (int(x0 / 1000 * w), int(y0 / 1000 * h), int(x1 / 1000 * w), int(y1 / 1000 * h))

_MODELS: dict[str, list[str]] = {}
def list_models(key: str, http: Http | None = None) -> list[str]:
    """このキーで使えるモデル(generateContent対応)の一覧。モデルの廃止・新規利用停止に自動で追従するために使う。"""
    if not key: return []
    if key in _MODELS: return _MODELS[key]
    try:
        r = (http or Http()).json("GET", "https://generativelanguage.googleapis.com/v1beta/models", params={"key": key, "pageSize": 200}, service="gemini-models", retries=1, timeout=30)
        names = [m["name"].split("/", 1)[-1] for m in r.get("models", []) if "generateContent" in (m.get("supportedGenerationMethods") or [])]
    except Exception: names = []
    _MODELS[key] = names; return names

def _ver(name: str) -> float:
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", name); return float(m.group(1)) if m else 0.0

def vision_candidates(keys: list[str], preferred: list[str], http: Http | None = None) -> list[str]:
    """顔認識に使うモデルの候補: 指定 → 使える Flash 系(新しい順・Liteは後) 。画像生成・音声・埋め込み用は除外。"""
    found = [n for k in keys for n in list_models(k, http)]
    flash = [n for n in dict.fromkeys(found) if "flash" in n and not re.search(r"image|tts|audio|live|embed|thinking-exp", n)]
    flash.sort(key=lambda n: (-_ver(n), "lite" in n, "preview" in n))
    return [m for m in dict.fromkeys([*preferred, *flash]) if m]

def image_candidates(key: str, preferred: str, http: Http | None = None) -> list[str]:
    found = [n for n in list_models(key, http) if "image" in n and "gemini" in n]
    found.sort(key=lambda n: ("flash" not in n, "lite" in n, -_ver(n)))
    return [m for m in dict.fromkeys([preferred, *found]) if m]

def detect_any(keys: list[str], img: Image.Image, models: list[str], http: Http | None = None) -> tuple[dict, list[str]]:
    """複数のキー×モデルで順に試す。戻り値: (結果, 失敗理由のリスト)。"""
    errs: list[str] = []
    for k in [x for x in dict.fromkeys(keys) if x]:
        for m in [x for x in dict.fromkeys(models) if x]:
            try:
                r = detect(k, img, m, http, raise_errors=True)
                if r: return r, errs
                errs.append(f"{m}: 顔が見つかりませんでした")
            except Exception as e: errs.append(f"{m}: {str(e)[:160]}")
    return {}, errs or ["Geminiのキーが設定されていません"]

FACES_PROMPT = ("このイラストに描かれている「顔のようなもの」をすべて挙げてください。キャラクター本人の顔、頭の上や体に付いたお面・帽子・マスコット・ぬいぐるみ・動物・アクセサリーの顔などを区別します。"
                "それぞれ label を character_face / mask / mascot / other のどれかにし、box_2d=[ymin,xmin,ymax,xmax](0〜1000に正規化)で、顔の輪郭の内側(髪は含めない)を囲んでください。"
                '本人の顔は、目・口・頬があり、首と体につながっている顔です。JSONのみ: {"faces":[{"label":"character_face","box_2d":[..]}]}')
PARTS_PROMPT = ("この画像はキャラクターの顔のアップです。このキャラクターの『左目』『右目』『口』の矩形を box_2d=[ymin,xmin,ymax,xmax](0〜1000に正規化)で返してください。"
                "目は白目・瞳・まつげを含む範囲。口が線だけの場合も、その線を囲む範囲。頭の上の飾りやお面の目は含めない。"
                'JSONのみ: {"left_eye":[..],"right_eye":[..],"mouth":[..]}')

def _ask(http: Http, key: str, model: str, img: Image.Image, prompt: str, max_side: int = 1024) -> dict:
    data, _ = _png_b64(img, max_side)
    r = http.json("POST", API.format(model=model), params={"key": key}, service="gemini-vision", timeout=120, json={
        "contents": [{"parts": [{"inline_data": {"mime_type": "image/png", "data": data}}, {"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0}})
    txt = "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"])
    return json.loads(re.search(r"[\{\[].*[\}\]]", txt, re.S).group(0))

def _boxlike(v):
    return v.get("box_2d") if isinstance(v, dict) else v

def detect(key: str, img: Image.Image, model: str = "gemini-2.5-flash", http: Http | None = None, raise_errors: bool = False) -> dict:
    """2段階: ①画像全体から「顔のようなもの」を全部挙げさせ、本人の顔(character_face のうち最も大きく、体に近いもの)を選ぶ
    ②その顔の周りを拡大した画像で、目と口を探させる(小さな顔でも正確に)。戻り値: {face, eyes:[l,r], mouth}(元画像座標)。"""
    if not key: return {}
    http = http or Http(); W, H = img.size
    try:
        j = _ask(http, key, model, img, FACES_PROMPT)
        items = j.get("faces", j) if isinstance(j, dict) else j
        cands = []
        for it in items if isinstance(items, list) else []:
            b = _box(_boxlike(it), W, H)
            if b: cands.append(((it.get("label") if isinstance(it, dict) else "") or "", b))
        if not cands and isinstance(j, dict) and j.get("face"): cands = [("character_face", _box(_boxlike(j["face"]), W, H))]
        chars = [c for c in cands if c[0] == "character_face" and c[1]] or [c for c in cands if c[0] not in ("mask", "mascot") and c[1]]
        if not chars: return {}
        face = max(chars, key=lambda c: ((c[1][2] - c[1][0]) * (c[1][3] - c[1][1]), c[1][3]))[1]       # 最も大きい(同程度なら下にある)顔
        fw, fh = face[2] - face[0], face[3] - face[1]; px, py = int(fw * 0.25), int(fh * 0.25)
        cx0, cy0, cx1, cy1 = max(face[0] - px, 0), max(face[1] - py, 0), min(face[2] + px, W), min(face[3] + py, H)
        crop = img.crop((cx0, cy0, cx1, cy1)); cw, ch = crop.size
        p = _ask(http, key, model, crop, PARTS_PROMPT, max_side=768)
        back = lambda b: (b[0] + cx0, b[1] + cy0, b[2] + cx0, b[3] + cy0) if b else None
        eyes = [back(_box(_boxlike(p.get(k)), cw, ch)) for k in ("left_eye", "right_eye")]; eyes = [e for e in eyes if e]
        mouth = back(_box(_boxlike(p.get("mouth")), cw, ch))
    except Exception:
        if raise_errors: raise
        return {}
    inside = lambda b: b[0] >= face[0] - fw * 0.1 and b[2] <= face[2] + fw * 0.1 and b[1] >= face[1] - fh * 0.1 and b[3] <= face[3] + fh * 0.1
    eyes = [e for e in eyes if inside(e)]; mouth = mouth if mouth and inside(mouth) and (mouth[1] + mouth[3]) / 2 > (face[1] + face[3]) / 2 else None
    if eyes and mouth and min(e[3] for e in eyes) > mouth[1]: mouth = None                     # 口が目より上はありえない
    return {"face": face, "eyes": sorted(eyes, key=lambda b: b[0]), "mouth": mouth}

# 生成する差分: ラベル → 指示(顔の中だけを変える)
VARIANTS = {
    "mouth_open": "口を大きく開けて「あ」と発音している口",
    "mouth_wide": "口を横に広げて「い」と発音している口",
    "mouth_round": "口をすぼめて丸くし「お」と発音している口",
    "eyes_closed": "両目を自然に閉じた状態(まばたき)。口や眉は元のまま",
    "expr_smile": "目を細めた明るい笑顔で、ほっぺをほんのり赤く(口は閉じたまま)",
    "expr_surprise": "目を見開いて驚いた表情で、頭の横に驚きを表す短い線(口は閉じたまま)",
    "expr_sad": "眉を下げた悲しい表情で、顔の上半分を少し青ざめさせる(口は閉じたまま)",
    "expr_angry": "眉をつり上げて怒った表情で、顔を赤らめ、頭の横に怒りマーク(💢)(口は閉じたまま)",
    "expr_panic": "焦った表情で、こめかみに冷や汗のしずく(口は閉じたまま)",
    "expr_cry": "目に涙を浮かべ、涙が頬をつたう泣き顔(口は閉じたまま)",
    "expr_depressed": "目線を落として落ち込み、顔の上半分が青ざめて縦線(ガーン)が入った表情(口は閉じたまま)",
    "expr_smug": "得意げなドヤ顔(片方の口角を上げ、目を少し細めて自信満々。口は閉じたまま)。頭の横にキラッとした小さな光",
    "expr_mock": "相手を小馬鹿にしたような嘲りの表情(半目で見下ろし、片方の口角だけ上げてニヤリ。口は閉じたまま)",
    # ポーズ: 顔・頭は動かさず、腕と手だけを変える(口パク・まばたきのパーツが顔に重なり続けるように)
    "pose_explain": "【ポーズ】片手を胸の前で開いて、何かを説明している腕と手",
    "pose_point": "【ポーズ】片手の人差し指で斜め上を指している腕と手",
    "pose_think": "【ポーズ】片手をあごに当てて考えている腕と手",
    "pose_joy": "【ポーズ】両手を上に挙げて喜んでいる腕と手",
    "pose_trouble": "【ポーズ】片手で頭の横をかいて困っている腕と手",
    "pose_surprise": "【ポーズ】両手を胸の前で広げて驚いている腕と手",
}
POSE_PROMPT = ("添付したキャラクターイラストを編集してください。変更するのは腕と手だけです: {what}。"
               "顔・表情・頭の位置と向き・髪・頭の上のお面や帽子・体の向き・服のデザイン・脚・足の位置・背景・構図・キャラの位置と大きさ・画風・線・色は元画像と完全に同じにしてください。"
               "画像全体のサイズと余白も変えないでください。")
EDIT_PROMPT = ("添付したキャラクターイラストを編集してください。変更するのはキャラクター本人の顔(と漫符を描く場合はその周り)だけです: {what}。"
               "漫符(顔色・怒りマーク・汗・縦線など)は、元イラストと同じ画風・線の色と太さ・塗り方で描いてください。"
               "頭の上のお面・帽子・マスコット・アクセサリー、髪型、輪郭、体、服、ポーズ、背景、構図、キャラの位置と大きさ、画風、線の太さ、色はすべて元画像と完全に同じにしてください。"
               "画像全体のサイズと余白も変えないでください。")

def edit_one(key: str, model: str, img: Image.Image, what: str, http: Http | None = None) -> Image.Image | None:
    http = http or Http(); data, k = _png_b64(img)
    r = http.json("POST", API.format(model=model), params={"key": key}, service="gemini-image", timeout=180, json={
        "contents": [{"parts": [{"inline_data": {"mime_type": "image/png", "data": data}}, {"text": (POSE_PROMPT.format(what=what.replace("【ポーズ】", "")) if what.startswith("【ポーズ】") else EDIT_PROMPT.format(what=what))}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]}})
    for p in r["candidates"][0]["content"]["parts"]:
        d = p.get("inlineData") or p.get("inline_data")
        if d and d.get("data"):
            out = Image.open(io.BytesIO(base64.b64decode(d["data"]))).convert("RGBA")
            return out.resize(img.size, Image.LANCZOS) if out.size != img.size else out
    return None

def make_variants(db, key: str, img: Image.Image, labels: list[str], cfg: dict, http: Http | None = None, log=None, sleep=None) -> dict[str, Image.Image]:
    """AI予算(再生成・編集枠)を予約してから1枚ずつ生成。指定モデルが使えなければ、使える画像モデルへ自動で切り替える。
    利用上限(429)は少し待って再試行。無料枠が無いキー(limit 0)なら理由を出して中止。"""
    import time as _t
    sleep = sleep or _t.sleep; out: dict[str, Image.Image] = {}; unit = float(cfg.get("usd_per_image", 0.039))
    models = image_candidates(key, cfg.get("model") or "gemini-2.5-flash-image", http); mi = 0
    for lb in labels:
        if lb not in VARIANTS: continue
        try: month, cat = budget.reserve(db, unit, "regen", allow_reserve_fund=True)
        except Exception:
            if log: log(f"{lb}: AI予算が不足のため自動生成しませんでした")
            break
        im, stop, tries = None, False, 0
        while mi < len(models):
            model = models[mi]
            try:
                im = edit_one(key, model, img, VARIANTS[lb], http); break
            except Exception as e:
                msg = str(e)[:300]; low = msg.lower()
                if "404" in msg or "not found" in low or "no longer available" in low or "not supported" in low:
                    if log: log(f"画像モデル {model} は使えないため次の候補へ切り替えます"); mi += 1; continue
                if "429" in msg and ("limit: 0" in low or "free_tier" in low or "freetier" in low):
                    if log: log(f"{lb}: このキーのプロジェクトには画像生成の無料枠がありません。請求先を設定したプロジェクトのキー(GEMINI_PAID_API_KEY)が必要です")
                    stop = True; break
                if ("429" in msg or "503" in msg or "unavailable" in low) and tries < 2:
                    tries += 1; sleep(30 * tries); continue          # 1分あたりの上限・混雑: 少し待って再試行
                if log: log(f"{lb}: 自動生成に失敗({msg[:160]})")
                if any(c in msg for c in ("400", "401", "403", "429", "billing", "PERMISSION")): stop = True
                break
        if im is not None:
            budget.commit(db, month, cat, unit, unit)
            budget.log_usage(db, project_id=None, provider="google", model=models[mi], kind="edit", units=1, unit_label="image", unit_cost=unit, cost_usd=unit, billed=True, category=cat, estimated_usd=unit)
            out[lb] = im; cfg["used_model"] = models[mi]
        else:
            budget.release(db, month, cat, unit)
        if stop or mi >= len(models):
            if log: log("画像編集AIを使えないため、残りの差分は作りませんでした" + ("" if mi < len(models) else "(このキーで使える画像モデルがありません)"))
            break
    return out
