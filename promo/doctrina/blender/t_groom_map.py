"""Швидка 2D-карта коренів волосся (без рендера): бік, фас, потилиця, верх.
Колір — довжина волосини. ../out/groom_map.png"""
import sys
sys.path.insert(0, "/home/user/Lec/promo/doctrina/blender")
import bpy, numpy as np
import hero, groom

bpy.ops.wm.read_factory_settings(use_empty=True)
H = hero.build(subsurf=1, hair=False, garments=False)
hd = groom.head_data(H)
rng = np.random.default_rng(5)
phases = rng.random(4) * 6.283
R, RN = groom._sample_tris(hd, lambda P, N: groom.scalp_fields(hd, P, phases)["dens"], 30000, rng)
F = groom.scalp_fields(hd, R, phases)
S = 900
img = np.zeros((S * 2, S * 2, 3), dtype=np.uint8) + 40
C = hd.C


def plot(ox, oy, P, col, ax_h, ax_v, sign_h=1.0, mask=None):
    sc = S / 0.26
    u = (ox + S / 2 + sign_h * (P[:, ax_h] - C[ax_h]) * sc).astype(int)
    v = (oy + S / 2 - (P[:, ax_v] - C[ax_v]) * sc).astype(int)
    ok = (u >= ox) & (u < ox + S) & (v >= oy) & (v < oy + S)
    if mask is not None:
        ok &= mask
    img[v[ok], u[ok]] = col[ok] if col.ndim == 2 else col


skin = np.array([150, 120, 105], dtype=np.uint8)
L = np.clip(F["L"] / 0.066, 0, 1)
col = np.stack([255 * (1 - L), 80 + 175 * L, 60 + 0 * L], axis=1).astype(np.uint8)
# бік (лівий, x>0): горизонталь −y (обличчя ліворуч), вертикаль z
plot(0, 0, hd.co, skin, 1, 2, 1.0, hd.co[:, 0] > 0)
plot(0, 0, R, col, 1, 2, 1.0, R[:, 0] > 0)
# фас: горизонталь x, вертикаль z, лише передня половина
plot(S, 0, hd.co, skin, 0, 2, 1.0, hd.nr[:, 1] < 0)
plot(S, 0, R, col, 0, 2, 1.0, RN[:, 1] < 0)
# потилиця
plot(0, S, hd.co, skin, 0, 2, -1.0, hd.nr[:, 1] > 0)
plot(0, S, R, col, 0, 2, -1.0, RN[:, 1] > 0)
# верх: горизонталь x, вертикаль −y (обличчя вгорі)
plot(S, S, hd.co, skin, 0, 1, 1.0, hd.nr[:, 2] > 0)
plot(S, S, R, col, 0, 1, 1.0, RN[:, 2] > 0)
im = bpy.data.images.new("map", S * 2, S * 2)
px = np.ones((S * 2, S * 2, 4), dtype=np.float32)
px[:, :, :3] = (img[::-1] / 255.0) ** 2.2
im.pixels.foreach_set(px.ravel())
im.filepath_raw = "/home/user/Lec/promo/doctrina/out/groom_map.png"
im.file_format = "PNG"
im.save()
print("map saved; roots", len(R))
