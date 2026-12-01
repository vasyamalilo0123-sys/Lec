"""Генерує власні текстури в ../tex (запуск системним python3 з Pillow):
    python3 gen_tex.py
- notebook_spread.png — розворот зошита з «рукописними» нотатками
- screen_placeholder.png — заглушка екрана 1170×2532
"""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, "..", "tex")
os.makedirs(TEX, exist_ok=True)


def notebook():
    rnd = random.Random(7)
    W, H = 2400, 1700
    img = Image.new("RGB", (W, H), (236, 230, 214))
    d = ImageDraw.Draw(img)
    # легка неоднорідність паперу
    noise = Image.effect_noise((W, H), 9).convert("L").filter(ImageFilter.GaussianBlur(1.2))
    img = Image.composite(img, Image.new("RGB", (W, H), (222, 215, 197)), noise.point(lambda v: 255 if v > 120 else 150))
    d = ImageDraw.Draw(img)
    line_gap = 62
    top = 150
    # лінійки
    for y in range(top, H - 60, line_gap):
        d.line([(0, y), (W, y)], fill=(170, 185, 205), width=2)
    # поля
    for x in (150, W // 2 + 150):
        d.line([(x, 0), (x, H)], fill=(214, 150, 150), width=2)
    # згин
    for i in range(60):
        a = int(70 * (1 - i / 60) ** 2)
        for x in (W // 2 - i, W // 2 + i):
            d.line([(x, 0), (x, H)], fill=(236 - a, 230 - a, 214 - a), width=1)

    ink = (28, 38, 96)

    def word(x, y, w, color=ink, width=3):
        """Псевдорукописне слово: ламана з випадковими петлями."""
        pts = []
        cx = x
        while cx < x + w:
            h = rnd.choice([10, 14, 18, 30, 12, 16, -12])
            pts.append((cx, y - rnd.uniform(2, 6)))
            pts.append((cx + rnd.uniform(3, 7), y - abs(h) if h > 0 else y + 12))
            pts.append((cx + rnd.uniform(8, 13), y - rnd.uniform(0, 4)))
            cx += rnd.uniform(11, 17)
        d.line(pts, fill=color, width=width, joint="curve")

    def text_line(x0, x1, y, color=ink):
        x = x0
        while x < x1 - 60:
            w = rnd.uniform(50, 190)
            w = min(w, x1 - x)
            word(x, y - 6, w, color)
            x += w + rnd.uniform(22, 40)

    def page(x0, x1, rows, heading=True, sketch=None):
        y = top
        if heading:
            word(x0 + 30, y - 12, rnd.uniform(380, 520), (120, 30, 30), 5)
            d.line([(x0 + 30, y + 8), (x0 + 560, y + 12)], fill=(120, 30, 30), width=3)
        for r in range(1, rows):
            yy = top + r * line_gap
            if sketch and sketch[0] <= r <= sketch[1]:
                continue
            if rnd.random() < 0.12:
                continue
            indent = 60 if rnd.random() < 0.25 else 0
            end = x1 - rnd.uniform(20, 260)
            if rnd.random() < 0.1:
                # виділений маркером рядок
                d.rectangle([x0 + indent - 6, yy - 40, end, yy + 4], fill=(246, 226, 120))
            text_line(x0 + indent, end, yy)
            if indent:
                d.ellipse([x0 + 22, yy - 26, x0 + 36, yy - 12], fill=ink)

    page(180, W // 2 - 70, 24)
    page(W // 2 + 180, W - 70, 15, heading=True, sketch=(7, 13))
    # схема на правій сторінці: кола й стрілки
    cx, cy = W // 2 + 520, top + 10 * line_gap
    for dx, lab in ((-260, 0), (0, 1), (260, 2)):
        d.rounded_rectangle([cx + dx - 95, cy - 60, cx + dx + 95, cy + 60], radius=22, outline=ink, width=4)
        word(cx + dx - 60, cy + 8, 120)
        if dx < 260:
            d.line([(cx + dx + 100, cy), (cx + dx + 160, cy)], fill=ink, width=4)
            d.polygon([(cx + dx + 160, cy - 10), (cx + dx + 160, cy + 10), (cx + dx + 176, cy)], fill=ink)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    img.save(os.path.join(TEX, "notebook_spread.png"))


def placeholder():
    W, H = 1170, 2532
    img = Image.new("RGB", (W, H), (11, 14, 20))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([70, 300, W - 70, 760], radius=60, fill=(22, 28, 40))
    d.rounded_rectangle([110, 360, 700, 420], radius=30, fill=(235, 238, 245))
    d.rounded_rectangle([110, 470, 950, 510], radius=20, fill=(110, 120, 140))
    d.rounded_rectangle([110, 540, 820, 580], radius=20, fill=(110, 120, 140))
    d.rounded_rectangle([110, 650, 560, 670], radius=10, fill=(255, 181, 71))
    for i in range(5):
        y = 860 + i * 250
        col = (22, 28, 40) if i != 1 else (30, 92, 68)
        d.rounded_rectangle([70, y, W - 70, y + 200], radius=50, fill=col)
        d.ellipse([120, y + 55, 210, y + 145], outline=(200, 205, 215) if i != 1 else (61, 220, 151), width=6)
        d.rounded_rectangle([260, y + 80, 260 + 500 + 60 * i, y + 120], radius=20, fill=(215, 220, 230))
    d.rounded_rectangle([70, H - 330, W - 70, H - 170], radius=80, fill=(255, 181, 71))
    d.rounded_rectangle([420, H - 60, 750, H - 46], radius=7, fill=(230, 230, 230))
    img.save(os.path.join(TEX, "screen_placeholder.png"))


if __name__ == "__main__":
    notebook()
    placeholder()
    print("ok")
