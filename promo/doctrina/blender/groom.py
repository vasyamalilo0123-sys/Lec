"""Грум героя: зачіска, брови, вії, щетина як об'єкти Curves (hair curves).

Усе генерується власним кодом на поверхні голови:
корені — семплінг трикутників за густиною, напрямне поле потоку по черепу,
напрямні пасма (guides) йдуть уздовж поверхні на заданій висоті, решта
волосин збирається довкола них у пасма з шумом.

Геометрія рахується в «системі голови у спокої» (простір арматури в позі
спокою: герой дивиться в −Y, зріст по Z). Сітку беремо вже позовану й
повертаємо назад оберненим перетворенням кістки head — тож повіки, щелепа
й міміка, виставлені кістками, враховані. Об'єкти прив'язуються до кістки
head і їдуть за головою.

    H = hero.build(hair=False, ...)
    G = groom.add_groom(H, quality=1.0)   # hair, brows, lashes, stubble, scalp
"""
import math, time
import bpy
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

import rigtools as rt

BODY_PREFIXES = ("spine", "breast", "clavicle", "shoulder", "upperarm", "lowerarm",
                 "wrist", "finger", "metacarpal", "pelvis", "upperleg", "lowerleg",
                 "foot", "toe", "root", "neck01")

# лінія росту волосся: азимут (0 — чоло, 90 — вухо, 180 — потилиця) → кут
# підвищення від центру черепа, градуси
HAIRLINE = [(0, 30), (15, 31), (30, 34), (41, 37), (49, 33), (55, 19), (60, 5),
            (66, -10), (70, -21), (87, -21), (91, -2), (96, 3), (112, 5), (122, -6),
            (135, -30), (150, -44), (180, -49)]

STYLE = dict(
    count=72000,          # волосин на голові при quality=1
    guides=2400,
    top_len=0.054, fringe_len=0.070, crown_len=0.034,
    fade_min=0.004, fade_max=0.020,
    top_vol=0.014, fringe_vol=0.027,
    sweep=0.62,           # частка бічного зачосу (у +X — ліворуч для героя)
    root_radius=38e-6, tip_radius=26e-6,
)


def _ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _norm(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


# ---------------------------------------------------------------------------
# Дані голови
# ---------------------------------------------------------------------------
class Head:
    pass


def head_data(H):
    """Позована сітка голови в системі голови у спокої + BVH."""
    body, rig, J = H["body"], H["rig"], H["joints"]
    bpy.context.view_layer.update()
    pb = rig.pose.bones["head"]
    Mh = pb.matrix @ pb.bone.matrix_local.inverted()      # спокій → поза (арматура)
    Minv = np.array(Mh.inverted())
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    co = co @ Minv[:3, :3].T + Minv[:3, 3]
    nr = np.empty(n * 3, dtype=np.float64)
    me.vertex_normals.foreach_get("vector", nr)
    nr = nr.reshape(-1, 3) @ Minv[:3, :3].T

    E = (J["l-eye"] + J["r-eye"]) / 2
    E = np.array(E)
    box = (co[:, 2] > E[2] - 0.20) & (co[:, 2] < E[2] + 0.16) & (np.abs(co[:, 0]) < 0.13) \
        & (co[:, 1] > E[1] - 0.09) & (co[:, 1] < E[1] + 0.23)
    names = [g.name for g in body.vertex_groups]
    bones = set(rig.data.bones.keys())
    kind = [0 if nm not in bones else (2 if nm.startswith(BODY_PREFIXES) else 1) for nm in names]
    headw = np.zeros(n)
    verts = me.vertices
    for i in np.nonzero(box)[0]:
        good = bad = 0.0
        for g in verts[i].groups:
            k = kind[g.group]
            if k == 1:
                good += g.weight
            elif k == 2:
                bad += g.weight
        if good + bad > 0:
            headw[i] = good / (good + bad)
    is_head = headw > 0.45

    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    tri = np.empty(nt * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    tri = tri.reshape(-1, 3)
    tri = tri[is_head[tri].all(axis=1)]
    ev.to_mesh_clear()

    used = np.unique(tri)
    remap = -np.ones(n, dtype=np.int64)
    remap[used] = np.arange(len(used))
    hd = Head()
    hd.co = co[used]
    hd.nr = _norm(nr[used])
    hd.tri = remap[tri]
    hd.E = E
    hd.C = E + np.array([0.0, 0.075, 0.02])           # центр черепа
    hd.eyes = (np.array(J["l-eye"]), np.array(J["r-eye"]))
    hd.bvh = BVHTree.FromPolygons([Vector(p) for p in hd.co], [tuple(t) for t in hd.tri])
    hd.rig = rig
    hd.H = H
    return hd


def _nearest(hd, P, prev_n=None):
    """Проєкція точок на поверхню голови: позиції й зовнішні нормалі."""
    Q = np.empty_like(P)
    N = np.empty_like(P)
    find = hd.bvh.find_nearest
    C = hd.C
    for i in range(len(P)):
        loc, nor, idx, dist = find(Vector(P[i]))
        if loc is None:
            Q[i] = P[i]
            N[i] = (P[i] - C)
            continue
        Q[i] = loc
        N[i] = nor
    N = _norm(N)
    flip = np.einsum("ij,ij->i", N, Q - C) < 0
    N[flip] = -N[flip]
    if prev_n is not None:
        N = _norm(0.5 * N + 0.5 * prev_n)
    return Q, N


# ---------------------------------------------------------------------------
# Поля на черепі
# ---------------------------------------------------------------------------
def _az_el(hd, P):
    d = _norm(P - hd.C)
    el = np.degrees(np.arcsin(np.clip(d[:, 2], -1, 1)))
    az = np.degrees(np.arctan2(d[:, 0], -d[:, 1]))        # 0 — чоло, + — ліворуч героя (+X)
    return az, el


def _hairline(az, phases):
    a = np.abs(az)
    xs = np.array([p[0] for p in HAIRLINE], dtype=float)
    ys = np.array([p[1] for p in HAIRLINE], dtype=float)
    hl = np.interp(a, xs, ys)
    r = np.radians(az)
    wob = 1.3 * np.sin(r * 7.0 + phases[0]) + 0.9 * np.sin(r * 17.0 + phases[1]) \
        + 0.6 * np.sin(r * 41.0 + phases[2])
    # праворуч і ліворуч лінія трохи різна
    wob += 0.8 * np.sin(r * 1.0 + phases[3])
    return hl + wob


def scalp_fields(hd, P, rng_phases, style=STYLE):
    """Густина, довжина, об'єм і ваги зон для точок на шкірі голови."""
    az, el = _az_el(hd, P)
    a = np.abs(az)
    hl = _hairline(az, rng_phases)
    dens = _ss(0.0, 4.5, el - hl)
    # вуха й усе, що стирчить убік нижче тім'я
    ear = (np.abs(P[:, 0]) > 0.0745) & (el < 10)
    dens = np.where(ear, 0.0, dens)
    top_w = _ss(26.0, 52.0, el)
    front_w = 1.0 - _ss(40.0, 58.0, a)
    long_w = np.maximum(top_w, front_w)
    # довжини
    fr = front_w * (1.0 - _ss(44.0, 62.0, el))            # чубчик біля лінії чола
    back = _ss(95.0, 145.0, a) * _ss(28.0, 58.0, el)      # маківка й потилиця згори
    L_long = style["top_len"] + (style["fringe_len"] - style["top_len"]) * fr \
        + (style["crown_len"] - style["top_len"]) * back
    t = np.clip((el - hl) / np.maximum(26.0 - hl, 1.0), 0.0, 1.0)
    L_fade = style["fade_min"] + (style["fade_max"] - style["fade_min"]) * t ** 0.9
    L = L_fade + (L_long - L_fade) * long_w
    # край лінії росту: короткі тонкі волоски, а не «стіна»
    edge = _ss(0.0, 8.0, el - hl)
    L = L * (1.0 - 0.78 * front_w * (1.0 - edge))
    vol = (style["top_vol"] + (style["fringe_vol"] - style["top_vol"]) * fr) * long_w \
        * (1.0 - 0.5 * back)
    return dict(az=az, el=el, hl=hl, dens=dens, long_w=long_w, fringe=fr, L=L, vol=vol)


def flow_field(hd, P, N, F, style=STYLE):
    """Напрям укладки (дотичний до поверхні) у точках P."""
    C = hd.C
    crown_dir = _norm(np.array([[-0.10, 0.50, 0.86]]))[0]
    crown = C + crown_dir * 0.092
    rad = P - crown
    rad = rad - N * np.einsum("ij,ij->i", rad, N)[:, None]
    dist = np.linalg.norm(P - crown, axis=1)
    rad = _norm(rad)
    # вихор довкола маківки
    sw = np.radians(55.0) * np.exp(-dist / 0.045)
    cr = np.cross(N, rad)
    rad = _norm(rad * np.cos(sw)[:, None] + cr * np.sin(sw)[:, None])
    fwd = np.array([0.0, -1.0, 0.0])
    side = np.array([1.0, 0.0, 0.0])
    up = np.array([0.0, 0.0, 1.0])
    s = style["sweep"]
    fr = F["fringe"][:, None]
    # тім'я: вперед-убік; чуб над чолом: убік і трохи назад (підйом дає об'єм)
    top = (fwd * 0.62 + side * s) * (1.0 - fr) + (side * 0.9 - fwd * 0.42) * fr
    top = top - N * np.einsum("ij,ij->i", top, N)[:, None]
    top = _norm(top)
    w = F["long_w"][:, None]
    f = rad * (1.0 - w) + top * w
    f = f - N * np.einsum("ij,ij->i", f, N)[:, None]
    return _norm(f)


# ---------------------------------------------------------------------------
# Семплінг коренів
# ---------------------------------------------------------------------------
def _sample_tris(hd, weight_fn, count, rng, oversample=2.2, max_rounds=8):
    """Корені на поверхні: weight_fn(P, N) → імовірність [0..1] у точці."""
    co, tri, nr = hd.co, hd.tri, hd.nr
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    cen = (a + b + c) / 3
    ncen = _norm(nr[tri[:, 0]] + nr[tri[:, 1]] + nr[tri[:, 2]])
    wv = np.maximum.reduce([weight_fn(a, nr[tri[:, 0]]), weight_fn(b, nr[tri[:, 1]]),
                            weight_fn(c, nr[tri[:, 2]]), weight_fn(cen, ncen)])
    p = area * (wv > 0)
    if p.sum() <= 0:
        return np.zeros((0, 3)), np.zeros((0, 3))
    # оцінка загальної «зваженої площі», щоб кількість не залежала від сітки
    p = p / p.sum()
    outP, outN = [], []
    got = 0
    for _ in range(max_rounds):
        m = int((count - got) * oversample) + 64
        ti = rng.choice(len(tri), size=m, p=p)
        r1 = np.sqrt(rng.random(m))
        r2 = rng.random(m)
        w0, w1, w2 = 1 - r1, r1 * (1 - r2), r1 * r2
        P = a[ti] * w0[:, None] + b[ti] * w1[:, None] + c[ti] * w2[:, None]
        N = _norm(nr[tri[ti, 0]] * w0[:, None] + nr[tri[ti, 1]] * w1[:, None]
                  + nr[tri[ti, 2]] * w2[:, None])
        keep = rng.random(m) < weight_fn(P, N)
        outP.append(P[keep])
        outN.append(N[keep])
        got += int(keep.sum())
        if got >= count:
            break
    P = np.concatenate(outP)[:count]
    N = np.concatenate(outN)[:count]
    return P, N


def _visible(hd, P, N, reach=0.03):
    """Чи дивиться точка назовні (відсікає порожнину рота, очниці)."""
    ok = np.ones(len(P), dtype=bool)
    rc = hd.bvh.ray_cast
    for i in range(len(P)):
        hit = rc(Vector(P[i] + N[i] * 0.0006), Vector(N[i]), reach)
        if hit[0] is not None:
            ok[i] = False
    return ok


# ---------------------------------------------------------------------------
# Напрямні пасма й волосини
# ---------------------------------------------------------------------------
def _walk(hd, P0, N0, f0, L, vol, K, rng, field=None, flick=0.0, wave=0.0, lift_pow=2.6,
          follow=0.22):
    """Пасмо йде по поверхні в напрямку f на висоті h(s). Повертає [n, K+1, 3]."""
    n = len(P0)
    q, nq, f = P0.copy(), N0.copy(), f0.copy()
    pts = np.empty((n, K + 1, 3))
    pts[:, 0] = q - nq * 0.0009
    h_prev = np.zeros(n)
    step = L / K
    phase = rng.random(n) * 6.283
    freq = 0.8 + rng.random(n) * 0.9
    for k in range(1, K + 1):
        s = k / K
        h = vol * (1.0 - (1.0 - s) ** lift_pow) + flick * s ** 3
        dh = h - h_prev
        dfoot = np.sqrt(np.maximum(step ** 2 - dh ** 2, (0.22 * step) ** 2))
        q, nq = _nearest(hd, q + f * dfoot[:, None], nq)
        f = f - nq * np.einsum("ij,ij->i", f, nq)[:, None]
        if field is not None and follow > 0:
            f = f * (1.0 - follow) + field(q, nq) * follow
        f = _norm(f)
        lat = np.cross(nq, f)
        wv = wave * np.sin(6.283 * freq * s + phase) * s
        pts[:, k] = q + nq * h[:, None] + lat * wv[:, None]
        h_prev = h
    return pts


def _resample(G, gi, ratio, K):
    """Точки вздовж напрямних G[gi] на частці довжини ratio; K сегментів."""
    Kg = G.shape[1] - 1
    s = np.linspace(0.0, 1.0, K + 1)[None, :] * ratio[:, None]
    x = s * Kg
    i0 = np.minimum(np.floor(x).astype(np.int64), Kg - 1)
    fr = (x - i0)[..., None]
    g = gi[:, None]
    return G[g, i0] * (1.0 - fr) + G[g, i0 + 1] * fr


def build_hair(hd, quality=1.0, style=STYLE, seed=5):
    rng = np.random.default_rng(seed)
    phases = rng.random(4) * 6.283
    t0 = time.time()

    def dens_fn(P, N):
        return scalp_fields(hd, P, phases, style)["dens"]

    count = int(style["count"] * quality)
    R, RN = _sample_tris(hd, dens_fn, count, rng)
    F = scalp_fields(hd, R, phases, style)
    n = len(R)

    # --- напрямні ------------------------------------------------------------
    ng = int(style["guides"] * (0.5 + 0.5 * quality))
    # більше напрямних там, де волосся довге
    pg = 1.0 - 0.35 * F["long_w"]
    gi_roots = rng.choice(n, size=min(ng, n), replace=False, p=pg / pg.sum())
    GP, GN = R[gi_roots], RN[gi_roots]
    GF = {k: v[gi_roots] for k, v in F.items()}

    def field(P, N):
        return flow_field(hd, P, N, scalp_fields(hd, P, phases, style), style)

    f0 = field(GP, GN)
    # недбалість: кожне пасмо трохи відхиляється від поля
    ang = np.radians(rng.normal(0.0, 24.0, len(GP)) * (0.3 + 0.7 * GF["long_w"]))
    lat = np.cross(GN, f0)
    f0 = _norm(f0 * np.cos(ang)[:, None] + lat * np.sin(ang)[:, None])
    gL = GF["L"] * rng.uniform(0.86, 1.08, len(GP))
    gvol = np.minimum(GF["vol"] * rng.uniform(0.55, 1.35, len(GP)), 0.42 * gL) \
        + np.minimum(0.0035, 0.38 * gL) * (1.0 - GF["long_w"])
    backw = _ss(95.0, 145.0, np.abs(GF["az"]))
    flick = rng.uniform(-0.002, 0.007, len(GP)) * GF["long_w"] * (1.0 - 0.8 * backw)
    wave = rng.uniform(0.0, 0.0022, len(GP)) * GF["long_w"] * (1.0 - 0.6 * backw)
    KG = 10
    G = _walk(hd, GP, GN, f0, gL, gvol, KG, rng, field=field, flick=flick, wave=wave,
              lift_pow=2.4 + 1.4 * GF["fringe"])
    # --- пасма другого рівня: сусідні напрямні зливаються в «пера» ----------
    lg = np.nonzero(gL > 0.028)[0]
    if len(lg) > 30:
        ns = max(8, len(lg) // 7)
        sup = rng.choice(lg, size=ns, replace=False)
        kds = KDTree(ns)
        for i, gi_ in enumerate(sup):
            kds.insert(Vector(GP[gi_]), i)
        kds.balance()
        own = np.array([sup[kds.find(Vector(GP[g]))[1]] for g in lg])
        sK = np.linspace(0.0, 1.0, KG + 1)[None, :, None]
        dR = (GP[lg] - GP[own])[:, None, :]
        shape = G[own] + dR                       # форма «старшого» пасма від власного кореня
        a = rng.uniform(0.35, 0.75, len(lg))[:, None, None]
        b = rng.uniform(0.30, 0.70, len(lg))[:, None, None]
        Gl = G[lg] * (1.0 - a * sK) + shape * (a * sK) - dR * b * sK ** 1.3
        Gl[:, 0] = G[lg][:, 0]
        G[lg] = Gl
    t1 = time.time()

    # --- волосини довкола напрямних -----------------------------------------
    kd = KDTree(len(GP))
    for i, p in enumerate(GP):
        kd.insert(Vector(p), i)
    kd.balance()
    gidx = np.empty(n, dtype=np.int64)
    for i in range(n):
        gidx[i] = kd.find(Vector(R[i]))[1]
    Lc = F["L"] * rng.uniform(0.68, 1.06, n)
    ratio = np.minimum(Lc / gL[gidx], 1.0)
    longm = Lc > 0.02
    clump = rng.uniform(0.55, 0.93, len(GP))[gidx] * rng.uniform(0.8, 1.0, n)
    fly = rng.random(n) < 0.02
    clump = np.where(fly, clump * 0.25, clump) * (0.2 + 0.8 * _ss(0.012, 0.036, Lc))
    off0 = (R - RN * 0.0009) - G[gidx, 0]

    def strands(mask, K):
        m = np.nonzero(mask)[0]
        if len(m) == 0:
            return np.zeros((0, K + 1, 3))
        P = _resample(G, gidx[m], ratio[m], K)
        s = np.linspace(0.0, 1.0, K + 1)[None, :, None]
        taper = 1.0 - clump[m][:, None, None] * (s ** 0.75)
        P = P + off0[m][:, None, :] * taper
        scale = (Lc[m] / 0.06)[:, None, None]
        amp = np.where(fly[m], 2.6, 1.0)[:, None, None]
        r1 = rng.normal(0.0, 1.0, (len(m), 1, 3))
        r2 = rng.normal(0.0, 1.0, (len(m), 1, 3))
        P = P + (r1 * 0.0007 * s + r2 * 0.0016 * s * s) * scale * amp
        P[:, 0] = R[m] - RN[m] * 0.0009
        return P

    long_pts = strands(longm, 9)
    short_pts = strands(~longm, 4)
    t2 = time.time()
    info = dict(roots=n, guides=len(GP), long=int(longm.sum()), short=int((~longm).sum()),
                t_guides=round(t1 - t0, 2), t_children=round(t2 - t1, 2))
    return [long_pts, short_pts], info, (R, RN, F)


# ---------------------------------------------------------------------------
# Брови
# ---------------------------------------------------------------------------
def build_brows(hd, quality=1.0, seed=9):
    rng = np.random.default_rng(seed)
    per = int(950 * quality)
    out = []
    E = hd.E
    for sgn, eye in ((1.0, hd.eyes[0]), (-1.0, hd.eyes[1])):
        t = rng.random(per * 2) ** 0.85
        v = rng.uniform(-1.0, 1.0, per * 2)
        # рідше на краях смуги
        keep = rng.random(per * 2) < (1.0 - 0.55 * np.abs(v) ** 2) * (1.0 - 0.5 * _ss(0.8, 1.0, t))
        t, v = t[keep][:per], v[keep][:per]
        ax = 0.0085 + 0.0505 * t
        arch = np.where(t < 0.66, np.sin(np.clip(t / 0.66, 0, 1) * math.pi / 2),
                        1.0 - 0.95 * ((t - 0.66) / 0.34) ** 1.5)
        zc = eye[2] + 0.0160 + 0.0075 * arch
        hw = 0.0056 - 0.0008 * _ss(0.0, 0.5, t) - 0.0030 * _ss(0.55, 1.0, t)
        z = zc + v * hw
        x = sgn * ax
        P0 = np.stack([x, np.full_like(x, E[1] - 0.10), z], axis=1)
        R = np.empty_like(P0)
        N = np.empty_like(P0)
        ok = np.zeros(len(P0), dtype=bool)
        for i in range(len(P0)):
            hit = hd.bvh.ray_cast(Vector(P0[i]), Vector((0, 1, 0)), 0.2)
            if hit[0] is not None:
                R[i] = hit[0]
                N[i] = hit[1]
                ok[i] = True
        R, N, t, v = R[ok], _norm(N[ok]), t[ok], v[ok]
        flip = N[:, 1] > 0
        N[flip] = -N[flip]
        phi = np.radians(78.0 + (14.0 - 78.0) * _ss(0.0, 0.32, t) - 34.0 * _ss(0.55, 1.0, t)
                         - 24.0 * v * _ss(0.08, 0.4, t) + rng.normal(0, 7.0, len(t)))
        d = np.stack([sgn * np.cos(phi), np.zeros(len(t)), np.sin(phi)], axis=1)
        d = _norm(d - N * np.einsum("ij,ij->i", d, N)[:, None])
        L = (0.0052 + 0.0042 * np.sin(np.clip(t / 0.7, 0, 1) * math.pi) ** 0.7
             - 0.0022 * _ss(0.7, 1.0, t)) * rng.uniform(0.75, 1.1, len(t))
        vol = np.minimum(0.0011 * rng.uniform(0.6, 1.4, len(t)), 0.3 * L)
        out.append(_walk(hd, R, N, d, L, vol, 4, rng, lift_pow=1.8))
    return np.concatenate(out) if out else np.zeros((0, 5, 3))


# ---------------------------------------------------------------------------
# Вії
# ---------------------------------------------------------------------------
def _eye_bvh(hd):
    H = hd.H
    eyes, rig = H["eyes"], H["rig"]
    pb = rig.pose.bones["head"]
    Minv = np.array((pb.matrix @ pb.bone.matrix_local.inverted()).inverted())
    dg = bpy.context.evaluated_depsgraph_get()
    ev = eyes.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ Minv[:3, :3].T + Minv[:3, 3]
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return BVHTree.FromPolygons([Vector(p) for p in co], polys)


def lid_margins(hd, step=0.0004):
    """Краї повік: межа між «видно очне яблуко» і «видно шкіру» у фронтальній
    проєкції. Повертає для кожного ока (upper[n,3], lower[n,3]) від внутрішнього
    кутика до зовнішнього."""
    ebvh = _eye_bvh(hd)
    res = []
    for sgn, eye in ((1.0, hd.eyes[0]), (-1.0, hd.eyes[1])):
        xs = np.arange(-0.020, 0.020, step)
        zs = np.arange(-0.015, 0.015, step)
        up, lo = [], []
        for dx in xs:
            col = []
            for dz in zs:
                o = Vector((eye[0] + dx, eye[1] - 0.06, eye[2] + dz))
                hb = hd.bvh.ray_cast(o, Vector((0, 1, 0)), 0.12)
                he = ebvh.ray_cast(o, Vector((0, 1, 0)), 0.12)
                vis = he[0] is not None and (hb[0] is None or he[3] < hb[3] - 1e-5)
                col.append((vis, hb[0], dz))
            vz = [c[2] for c in col if c[0]]
            if len(vz) < 2:
                continue
            ztop, zbot = max(vz), min(vz)
            pu = pl = None
            for vis, hp, dz in col:
                if hp is None:
                    continue
                if dz > ztop and pu is None:
                    pu = hp
                if dz < zbot:
                    pl = hp
            if pu is not None and pl is not None:
                up.append((dx * sgn, np.array(pu)))
                lo.append((dx * sgn, np.array(pl)))
        up.sort(key=lambda a: a[0])
        lo.sort(key=lambda a: a[0])
        res.append((sgn, np.array([p for _, p in up]), np.array([p for _, p in lo])))
    return res


def build_lashes(hd, quality=1.0, seed=13):
    rng = np.random.default_rng(seed)
    out = []
    for sgn, up, lo in lid_margins(hd):
        if len(up) < 12:
            print("groom: око закрите або не знайдено край повік — вії пропущено")
            continue
        for margin, tr, cnt, Lmax, kind in ((up, (0.10, 0.98), int(130 * quality), 0.0082, 1),
                                            (lo, (0.22, 0.96), int(60 * quality), 0.0042, -1)):
            m = len(margin)
            t = np.sort(rng.uniform(tr[0], tr[1], cnt))
            idx = t * (m - 1)
            i0 = np.minimum(idx.astype(int), m - 2)
            fr = (idx - i0)[:, None]
            R = margin[i0] * (1 - fr) + margin[i0 + 1] * fr
            R = R + rng.normal(0, 0.00025, R.shape)
            prof = np.sin(np.clip((t - tr[0]) / (tr[1] - tr[0]), 0, 1) * math.pi) ** 0.6
            L = Lmax * (0.5 + 0.5 * prof) * rng.uniform(0.75, 1.08, cnt)
            fwd = np.array([0.0, -1.0, 0.0])
            upv = np.array([0.0, 0.0, 1.0])
            lat = np.array([sgn, 0.0, 0.0])
            fan = (t - 0.42) * 1.15 + rng.normal(0, 0.08, cnt)
            d0 = _norm(fwd[None, :] * 0.8 + upv[None, :] * (-0.30 * kind)
                       + lat[None, :] * fan[:, None] + rng.normal(0, 0.05, (cnt, 3)))
            curl = (0.42 if kind > 0 else 0.20) * kind
            K = 4
            s = np.linspace(0, 1, K + 1)[None, :, None]
            P = R[:, None, :] + L[:, None, None] * (d0[:, None, :] * s + upv[None, None, :] * curl * s * s)
            out.append(P)
    return np.concatenate(out) if out else np.zeros((0, 5, 3))


# ---------------------------------------------------------------------------
# Щетина
# ---------------------------------------------------------------------------
def stubble_density(hd, P, N):
    E = hd.E
    ax = np.abs(P[:, 0])
    dz = P[:, 2] - E[2]
    yb = P[:, 1] - E[1]
    upper = -0.056 + (-0.014 + 0.056) * _ss(-0.02, 0.066, yb)
    d = _ss(0.0, 0.016, upper - dz) * (0.45 + 0.55 * _ss(0.0, 0.03, upper - dz))
    # підборіддя та лінія щелепи густіші
    d = np.maximum(d, _ss(-0.080, -0.092, dz) * (ax < 0.03) * (yb < 0.0))
    # вуса
    mu = (1.0 - _ss(0.017, 0.030, ax)) * _ss(-0.0500, -0.0530, dz) * (dz > -0.0605) * (yb < -0.012)
    d = np.maximum(d, mu * 0.7)
    # шия: згасання
    d = d * (1.0 - _ss(-0.112, -0.142, dz)) * (0.55 + 0.45 * _ss(-0.3, 0.2, N[:, 2]))
    # не за вухом і не на вусі; на шиї — лише спереду, під щелепою
    d = d * (yb < 0.082) * (ax < 0.0745)
    d = d * np.where(dz < -0.05, 1.0 - _ss(0.045, 0.068, yb), 1.0)
    # губи
    hh = np.where(dz > -0.0705, 0.0118, 0.0108)
    lips = (ax / 0.0305) ** 2 + ((dz + 0.0705) / hh) ** 2
    d = d * _ss(0.95, 1.25, lips)
    # ніс і ніздрі
    d = d * np.where((dz > -0.0515) & (ax < 0.022) & (yb < -0.01), 0.0, 1.0)
    # лише обличчя спереду та з боків
    d = d * (N[:, 1] < 0.55)
    return np.clip(d, 0.0, 1.0)


def build_stubble(hd, quality=1.0, seed=17):
    rng = np.random.default_rng(seed)
    cnt = int(24000 * quality)
    R, N = _sample_tris(hd, lambda P, Nn: stubble_density(hd, P, Nn), cnt, rng)
    if len(R) == 0:
        return np.zeros((0, 3, 3))
    ok = _visible(hd, R, N)
    R, N = R[ok], N[ok]
    n = len(R)
    L = rng.uniform(0.0009, 0.0019, n)
    down = np.array([0.0, 0.05, -1.0])
    d = down[None, :] - N * (N @ down)[:, None]
    d = _norm(_norm(d) * 0.75 + N * 0.7 + rng.normal(0, 0.22, (n, 3)))
    s = np.array([0.0, 0.5, 1.0])[None, :, None]
    P = (R - N * 0.0003)[:, None, :] + d[:, None, :] * (L[:, None, None] * s) \
        + np.array([0, 0, -1.0])[None, None, :] * (L[:, None, None] * 0.12 * s * s)
    return P


# ---------------------------------------------------------------------------
# Об'єкти Blender
# ---------------------------------------------------------------------------
def hair_material(name, melanin=0.91, redness=0.06, roughness=0.5, random_color=0.12):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    h = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    h.parametrization = "MELANIN"
    h.inputs["Melanin"].default_value = melanin
    h.inputs["Melanin Redness"].default_value = redness
    h.inputs["Roughness"].default_value = roughness
    h.inputs["Radial Roughness"].default_value = 0.6
    h.inputs["Coat"].default_value = 0.0
    h.inputs["IOR"].default_value = 1.45
    h.inputs["Random Color"].default_value = random_color
    h.inputs["Random Roughness"].default_value = 0.15
    nt.links.new(h.outputs[0], out.inputs[0])
    return m


def scalp_material():
    """Темна «підкладка» коренів: щоб шкіра не просвічувала між волосинами."""
    m = bpy.data.materials.new("ScalpShade")
    m.use_nodes = True
    nt = m.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    df = nt.nodes.new("ShaderNodeBsdfDiffuse")
    df.inputs["Color"].default_value = (0.030, 0.021, 0.016, 1)
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "shade"
    nt.links.new(at.outputs["Fac"], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(df.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


def make_curves(name, groups, radius, material):
    """groups: список масивів [n, K, 3]; radius: (корінь, кінчик) або список пар."""
    cu = bpy.data.hair_curves.new(name)
    sizes, pos, rad = [], [], []
    if isinstance(radius, tuple):
        radius = [radius] * len(groups)
    for P, (r0, r1) in zip(groups, radius):
        if len(P) == 0:
            continue
        n, K = P.shape[0], P.shape[1]
        sizes.extend([K] * n)
        pos.append(P.reshape(-1, 3))
        s = np.linspace(0.0, 1.0, K)
        rr = r0 + (r1 - r0) * s ** 1.4
        rad.append(np.tile(rr, n))
    if not sizes:
        sizes, pos, rad = [2], [np.zeros((2, 3))], [np.zeros(2)]
    cu.add_curves(sizes)
    pos = np.concatenate(pos).astype(np.float32)
    rad = np.concatenate(rad).astype(np.float32)
    cu.attributes["position"].data.foreach_set("vector", pos.ravel())
    ra = cu.attributes.get("radius") or cu.attributes.new("radius", "FLOAT", "POINT")
    ra.data.foreach_set("value", rad)
    cu.materials.append(material)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def brow_shade(hd, P, N):
    out = np.zeros(len(P))
    for sgn, eye in ((1.0, hd.eyes[0]), (-1.0, hd.eyes[1])):
        ax = P[:, 0] * sgn
        t = (ax - 0.0085) / 0.0505
        tc = np.clip(t, 0, 1)
        arch = np.where(tc < 0.66, np.sin(np.clip(tc / 0.66, 0, 1) * math.pi / 2),
                        1.0 - 0.95 * ((np.clip(tc, 0.66, 1) - 0.66) / 0.34) ** 1.5)
        zc = eye[2] + 0.0160 + 0.0075 * arch
        hw = 0.0056 - 0.0008 * _ss(0.0, 0.5, tc) - 0.0030 * _ss(0.55, 1.0, tc)
        v = np.abs(P[:, 2] - zc) / hw
        sh = (1.0 - _ss(0.6, 1.5, v)) * _ss(-0.08, 0.06, t) * (1.0 - _ss(0.95, 1.08, t))
        out = np.maximum(out, sh * (N[:, 1] < 0.2) * (P[:, 1] < hd.E[1] + 0.03))
    return out


def make_scalp_cap(hd, phases, style=STYLE):
    F = scalp_fields(hd, hd.co, phases, style)
    shade = F["dens"] * (0.30 + 0.62 * _ss(0.005, 0.022, F["L"]))
    shade = np.maximum(shade, 0.42 * brow_shade(hd, hd.co, hd.nr))
    shade = np.maximum(shade, 0.15 * stubble_density(hd, hd.co, hd.nr))
    keep_v = shade > 0.01
    tri = hd.tri[keep_v[hd.tri].any(axis=1)]
    used = np.unique(tri)
    remap = -np.ones(len(hd.co), dtype=np.int64)
    remap[used] = np.arange(len(used))
    me = bpy.data.meshes.new("Hero_ScalpShade")
    co = hd.co[used] + hd.nr[used] * 0.00035
    me.from_pydata([tuple(p) for p in co], [], [tuple(t) for t in remap[tri]])
    a = me.attributes.new("shade", "FLOAT", "POINT")
    a.data.foreach_set("value", shade[used].astype(np.float32))
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(scalp_material())
    ob = bpy.data.objects.new("Hero_ScalpShade", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.visible_shadow = False
    return ob


def add_groom(H, quality=1.0, style=None, seed=5, scalp_shade=True):
    st = dict(STYLE)
    st.update(style or {})
    t0 = time.time()
    hd = head_data(H)
    rig = H["rig"]
    hair_groups, info, (R, RN, F) = build_hair(hd, quality, st, seed)
    hmat = hair_material("HeroHair")
    dmat = hair_material("HeroBrow", melanin=0.93, redness=0.12, roughness=0.38, random_color=0.06)
    r0, r1 = st["root_radius"], st["tip_radius"]
    # стрижене волосся має тупий зріз: кінчик майже тієї ж товщини
    hair = make_curves("Hero_Hair", hair_groups, [(r0, r1), (r0, r1)], hmat)
    brows = make_curves("Hero_Brows", [build_brows(hd, quality)], (40e-6, 12e-6), dmat)
    lmat = hair_material("HeroLash", melanin=0.97, redness=0.05, roughness=0.5, random_color=0.0)
    lashes = make_curves("Hero_Lashes", [build_lashes(hd, quality)], (48e-6, 14e-6), lmat)
    stubble = make_curves("Hero_Stubble", [build_stubble(hd, quality)], (36e-6, 20e-6), dmat)
    res = dict(hair=hair, brows=brows, lashes=lashes, stubble=stubble)
    if scalp_shade:
        rng = np.random.default_rng(seed)
        phases = rng.random(4) * 6.283          # ті самі фази, що в build_hair
        res["scalp"] = make_scalp_cap(hd, phases, st)
    for ob in res.values():
        rt.parent_to_bone_keep(ob, rig, "head", Matrix.Identity(4))
    info["t_total"] = round(time.time() - t0, 2)
    info["brows"] = len(brows.data.curves)
    info["lashes"] = len(lashes.data.curves)
    info["stubble"] = len(stubble.data.curves)
    res["info"] = info
    print("groom:", info)
    bpy.context.view_layer.update()
    return res
