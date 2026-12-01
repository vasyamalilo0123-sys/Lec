"""Хват телефона правою рукою: корпус лежить на основних фалангах, кінчики
пальців огинають ліве ребро, мізинець під нижнім ребром, великий палець над
екраном. Числа дібрано за пробними рендерами (t_hand.py)."""
import math, random
import bpy
from mathutils import Vector, Matrix, Quaternion
import rigtools as rt

PW, PH, PT = 0.0715, 0.1467, 0.0078

# додаткові кути до пози спокою (у спокої пальці вже трохи зігнуті)
FINGERS = {
    2: (-12, 66, 40, 4),
    3: (-12, 74, 42, 0),
    4: (-10, 78, 42, -3),
    5: (10, 60, 30, -14),
}
PHONE = dict(edge_in=0.006, up=0.036, tilt=8.0, top_tilt=8.0)
# точка над екраном у координатах телефона (м), куди дивиться подушечка
THUMB_HOVER = (0.006, 0.004, 0.017)
THUMB_PRESS = (0.006, 0.004, 0.0075)


def _posed(rig, name, tail=False):
    pb = rig.pose.bones[name]
    return (pb.tail if tail else pb.head).copy()


def _dominant_groups(body):
    names = [g.name for g in body.vertex_groups]
    dom = []
    for v in body.data.vertices:
        best, bw = None, 0.0
        for g in v.groups:
            if g.weight > bw:
                best, bw = names[g.group], g.weight
        dom.append(best)
    return dom


def phone_matrix(rig, body, side="R", edge_in=0.006, up=0.036, tilt=0.0,
                 top_tilt=8.0, clearance=0.0006):
    """Матриця телефона (простір арматури) за вже зігнутими пальцями.
    Корпус «сідає» на долоню й основні фаланги: площину задають кути, а
    глибину добираємо так, щоб жодна вершина опори не проходила крізь спинку."""
    O, d, r, n = rt.hand_frame(rig, side)
    pip = _posed(rig, "finger3-2." + side)
    dd = Quaternion(r, math.radians(tilt)) @ d
    if (Quaternion(r, math.radians(10)) @ d).dot(n) < 0:
        dd = Quaternion(r, math.radians(-tilt)) @ d      # tilt>0 піднімає край біля пальців
    x = -dd
    a = math.radians(top_tilt)
    upv = (r * math.cos(a) + dd * math.sin(a))
    upv = (upv - x * upv.dot(x)).normalized()
    z = x.cross(upv).normalized()
    if z.dot(n) < 0:
        z = -z
    x = upv.cross(z).normalized()
    if x.dot(-dd) < 0:
        x = -x
    # центр у площині
    c = pip + x * (PW / 2 + edge_in) + upv * up
    # посадка по глибині
    saved = [(m, m.show_viewport) for m in body.modifiers]
    for m in body.modifiers:
        m.show_viewport = (m.type == "ARMATURE")
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    dom = _dominant_groups(body)
    sfx = "." + side
    zmax = -1e9
    nb = len(body.data.vertices)
    for i, v in enumerate(me.vertices):
        if i >= nb:
            break
        g = dom[i]
        if not g or not g.endswith(sfx):
            continue
        if g.startswith("finger1-") or (g.startswith("finger") and g[8] in "23"):
            continue
        p = v.co - c
        px, py = p.dot(x), p.dot(upv)
        if abs(px) < PW / 2 - 0.004 and abs(py) < PH / 2 - 0.004:
            zmax = max(zmax, p.dot(z))
    ev.to_mesh_clear()
    for m, sv in saved:
        m.show_viewport = sv
    c = c + z * (zmax + clearance + PT / 2)
    M = Matrix.Identity(4)
    for k, v in enumerate((x, upv, z)):
        M[0][k], M[1][k], M[2][k] = v.x, v.y, v.z
    M[0][3], M[1][3], M[2][3] = c.x, c.y, c.z
    return M


def _thumb_axes(rig, side):
    O, d, r, n = rt.hand_frame(rig, side)
    B = rig.data.bones
    b1 = B["finger1-1." + side]
    t = (b1.tail_local - b1.head_local).normalized()
    fa = t.cross(n).normalized()
    if (Quaternion(fa, math.radians(10)) @ t).dot(-r) < 0:
        fa = -fa
    b3 = B["finger1-3." + side]
    t3 = (b3.tail_local - b3.head_local).normalized()
    pad = ((Quaternion(fa, math.radians(10)) @ t3) - t3).normalized()
    return d, r, n, fa, pad


def set_thumb(rig, side, p):
    """p: ar, ad, an — повороти першої кістки довкола осей кисті (r, d, n);
    f1, f2, f3 — згин суглобів."""
    d, r, n, fa, pad = _thumb_axes(rig, side)
    names = ["finger1-%d.%s" % (k, side) for k in (1, 2, 3)]
    for nm in names:
        pb = rig.pose.bones[nm]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
    rt.bend(rig, names[0], fa, p["f1"])
    rt.bend(rig, names[0], n, p["an"])
    rt.bend(rig, names[0], d, p["ad"])
    rt.bend(rig, names[0], r, p["ar"])
    rt.bend(rig, names[1], fa, p["f2"])
    rt.bend(rig, names[2], fa, p["f3"])


def solve_thumb(rig, side, M_phone, target, iters=420, seed=3, start=None):
    """Добір кутів великого пальця: кінчик — у точку target (координати
    телефона), подушечка дивиться на екран."""
    d, r, n, fa, pad = _thumb_axes(rig, side)
    names = ["finger1-%d.%s" % (k, side) for k in (1, 2, 3)]
    pbs = [rig.pose.bones[nm] for nm in names]
    Minv = M_phone.inverted()
    Rinv = Minv.to_3x3()
    R3rest_inv = pbs[2].bone.matrix_local.to_3x3().inverted()
    tgt = Vector(target)
    keys = ("ar", "ad", "an", "f1", "f2", "f3")
    lim = dict(ar=(-70, 70), ad=(-70, 70), an=(-70, 70), f1=(-20, 45),
               f2=(-5, 55), f3=(-5, 65))
    cur = dict(start or dict(ar=0, ad=0, an=0, f1=10, f2=15, f3=20))

    def cost(p):
        set_thumb(rig, side, p)
        bpy.context.view_layer.update()
        tip = Minv @ pbs[2].tail
        mid = Minv @ pbs[2].head
        base = Minv @ pbs[1].head
        padv = Rinv @ (pbs[2].matrix.to_3x3() @ (R3rest_inv @ pad))
        e = (tip - tgt).length * 100.0
        e += 1.6 * (1.0 + padv.z)                    # подушечка — до скла
        e += 80.0 * max(0.0, 0.010 - mid.z) + 80.0 * max(0.0, 0.011 - base.z)
        e += 0.5 * max(0.0, (mid.z - tip.z) * 100 - 1.2)   # не «дзьобати» нігтем
        e += 0.003 * sum(abs(p[k]) for k in keys)
        return e

    rnd = random.Random(seed)
    best = cost(cur)
    step = 20.0
    for i in range(iters):
        trial = dict(cur)
        for k in rnd.sample(keys, 2):
            trial[k] = min(lim[k][1], max(lim[k][0], cur[k] + rnd.uniform(-step, step)))
        c = cost(trial)
        if c < best:
            best, cur = c, trial
        if i % 60 == 59:
            step *= 0.7
    cost(cur)
    return cur, best


def apply(rig, body, side="R", fingers=None, phone=None, thumb_target=THUMB_HOVER,
          thumb=None):
    rt.curl_fingers(rig, side, fingers or FINGERS)
    bpy.context.view_layer.update()
    M = phone_matrix(rig, body, side, **(phone or PHONE))
    if thumb is None:
        thumb, err = solve_thumb(rig, side, M, thumb_target)
        print("thumb", {k: round(v, 1) for k, v in thumb.items()}, "err", round(err, 3))
    else:
        set_thumb(rig, side, thumb)
    bpy.context.view_layer.update()
    return M, thumb
