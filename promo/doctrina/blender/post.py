"""Постобробка кадру: м'яке світіння яскравих ділянок (halation), віньєтка,
легка хроматична аберація по краях, плівкове зерно.
    python3 post.py in.png out.png [seed]
"""
import sys
import numpy as np
from PIL import Image, ImageFilter


def _blur(a, r):
    out = np.empty_like(a)
    for c in range(3):
        im = Image.fromarray((np.clip(a[..., c], 0, 1) * 65535).astype(np.uint16))
        out[..., c] = np.asarray(im.filter(ImageFilter.GaussianBlur(r)), dtype=np.float32) / 65535
    return out


def grade(src, dst, seed=1, bloom=0.55, grain=0.018, vignette=0.32, ca=0.0012):
    im = Image.open(src)
    a = np.asarray(im).astype(np.float32)
    a = a[..., :3] / (65535.0 if a.max() > 255 else 255.0)
    h, w, _ = a.shape
    s = w / 1920.0
    lin = a ** 2.2
    # світіння: лише справді яскраве, два радіуси, тепле широке гало
    hi = np.clip(lin - 0.55, 0, None)
    b1 = _blur(hi, 6 * s)
    b2 = _blur(hi, 28 * s) * np.array([1.0, 0.72, 0.5], dtype=np.float32)
    lin = lin + bloom * (0.6 * b1 + 0.9 * b2)
    # хроматична аберація: червоний і синій канали трохи розходяться від центру
    if ca:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        cx, cy = (w - 1) / 2, (h - 1) / 2
        def shift(ch, k):
            xs = np.clip(cx + (xx - cx) * (1 + k), 0, w - 1).astype(np.int32)
            ys = np.clip(cy + (yy - cy) * (1 + k), 0, h - 1).astype(np.int32)
            return ch[ys, xs]
        lin[..., 0] = shift(lin[..., 0], -ca)
        lin[..., 2] = shift(lin[..., 2], ca)
    # віньєтка
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / 1.414
    lin *= (1 - vignette * np.clip(r, 0, 1) ** 2.4)[..., None]
    out = np.clip(lin, 0, 1) ** (1 / 2.2)
    # легкий контраст у тінях і теплі світла / холодні тіні
    lum = out.mean(axis=2, keepdims=True)
    out = out + (lum - 0.5) * 0.04 * np.array([1.0, 0.2, -1.0], dtype=np.float32)
    # зерно: дрібне, сильніше в середніх тонах
    rng = np.random.default_rng(seed)
    g = rng.normal(0, 1, (h, w)).astype(np.float32)
    g = np.asarray(Image.fromarray(g).filter(ImageFilter.GaussianBlur(0.6 * s)), dtype=np.float32)
    g = g / (g.std() + 1e-6)
    amp = grain * (0.35 + 1.3 * (1 - np.abs(lum[..., 0] - 0.45) * 1.6).clip(0, 1))
    out = out + (g * amp)[..., None]
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(dst)


if __name__ == "__main__":
    grade(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1)
