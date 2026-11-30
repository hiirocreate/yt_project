"""テスト用の合成キャラクター(ChatGPT画像の代わり)。白背景+位置/倍率ずらしの差分を生成して、背景透過・位置合わせ・差分抽出を検証する。"""
from PIL import Image, ImageDraw

def draw(mouth="closed", eyes="open", expr="neutral", size=(900, 1500), bg=(255, 255, 255, 255), scale=1.0, shift=(0, 0)):
    im = Image.new("RGBA", size, bg); d = ImageDraw.Draw(im); W, H = size
    def S(x, y): return (x * scale + (W * (1 - scale) / 2) + shift[0], y * scale + (H * (1 - scale) / 2) + shift[1])
    def box(x0, y0, x1, y1): a = S(x0, y0); b = S(x1, y1); return [a[0], a[1], b[0], b[1]]
    d.rounded_rectangle(box(260, 520, 640, 1380), 90, fill=(60, 90, 200, 255))                    # 胴体(衣装)
    d.ellipse(box(320, 120, 580, 220), fill=(40, 25, 35, 255)); d.ellipse(box(240, 130, 660, 560), fill=(40, 25, 35, 255))   # 後ろ髪
    d.ellipse(box(290, 170, 610, 540), fill=(250, 220, 200, 255))                                  # 顔
    d.pieslice(box(280, 150, 620, 400), 180, 360, fill=(40, 25, 35, 255))                          # 前髪
    for cx in (380, 520):
        if eyes == "open":
            d.ellipse(box(cx - 32, 350, cx + 32, 410), fill=(255, 255, 255, 255)); d.ellipse(box(cx - 16, 357, cx + 16, 405), fill=(60, 120, 200, 255)); d.ellipse(box(cx - 6, 368, cx + 6, 388), fill=(10, 10, 20, 255))
        else: d.arc(box(cx - 34, 365, cx + 34, 405), 200, 340, fill=(30, 20, 30, 255), width=6)
        dy = {"neutral": 0, "angry": 14, "surprise": -22}.get(expr, 0); d.line([S(cx - 34, 320 + dy), S(cx + 34, 312 + (dy if expr != "angry" else -dy))], fill=(40, 25, 35, 255), width=7)  # 眉
    if mouth == "closed": d.arc(box(430, 440, 470, 475), 20, 160, fill=(170, 70, 80, 255), width=5)
    elif mouth == "open": d.ellipse(box(425, 435, 475, 490), fill=(80, 20, 30, 255))
    elif mouth == "wide": d.ellipse(box(405, 445, 495, 470), fill=(80, 20, 30, 255))
    elif mouth == "round": d.ellipse(box(435, 440, 465, 480), fill=(80, 20, 30, 255))
    elif mouth == "small": d.ellipse(box(440, 445, 460, 465), fill=(80, 20, 30, 255))
    return im
