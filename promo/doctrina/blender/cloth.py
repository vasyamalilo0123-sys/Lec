"""Одяг героя через симуляцію тканини.

    out = cloth.dress(H)        # H = hero.build(..., garments=False)
    out["top"], out["trousers"] — статичні сітки в кінцевій позі.

Викрійка будується довкола тіла в позі спокою, риг плавно переводиться з пози
спокою в кінцеву, тканина симулюється (тіло, стільниця, сидіння — колайдери),
останній кадр знімається як статична сітка й кешується на диск.
"""
import bpy, bmesh, hashlib, heapq, json, math, os, time
import numpy as np
from mathutils import Vector, Quaternion, Matrix
from mathutils.bvhtree import BVHTree

import looks, wardrobe

VERSION = "c12"
CACHE_DIR = "/home/user/Lec/promo/doctrina/cache"

DESK_TOP_Z = 0.74
SEAT_Z = 0.46

TOP = dict(
    hem_z=0.868,             # низ світшота в позі спокою (лінія стегон)
    collar_drop=-0.008,       # горловина вище суглоба шиї на стільки (ззаду)
    collar_tilt=28.0,        # нахил площини горловини: спереду нижче
    cuff_back=0.012,         # край манжети відносно зап'ястка (до ліктя)
    off_torso=0.024, off_sleeve=0.017, off_cuff=0.008, off_hem=0.024, off_collar=0.0065,
    band_cuff=0.050, band_hem=0.055, band_collar=0.020,
    pin_cuff=1.0, pin_hem=0.5, pin_collar=1.0,   # низ тримається лише на крижах
    elastic=0.04,            # резинка низу: вільна, трохи стягнута
    grow=-0.06,              # запас тканини: довжини спокою на 6 % більші
    free_front_z=1.03,       # перед нижче цієї висоти не стикається з тілом (складка в паху)
    armpit_r=0.055,          # зона пахви без зіткнень (там тіло перетинає саме себе)
    mass=0.32, tension=28.0, compression=28.0, shear=16.0, bending=3.0,
    thickness=0.0034, distance=0.0045,
    color=(0.36, 0.345, 0.32),
)
BOTTOM = dict(
    waist_z=1.01, ankle_z=0.108,
    off_leg=0.016, off_waist=0.0075, off_ankle=0.024,
    band_waist=0.035, pin_waist=1.0, elastic=0.0,
    grow=-0.05,
    mass=0.4, tension=40.0, compression=40.0, shear=25.0, bending=4.0,
    thickness=0.0022,
    color=(0.040, 0.046, 0.058),
)
SIM = dict(pose_frames=42, desk_from=40, desk_to=54, end=70, quality=9, coll_quality=3)


# --------------------------------------------------------------------------
# допоміжне
# --------------------------------------------------------------------------
def _active(ob):
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.view_layer.objects:
        o.select_set(o is ob)


def _smoothstep(a, b, x):
    if b <= a:
        return 1.0 if x >= b else 0.0
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _extract(body, keep, name):
    """Скопіювати частину поверхні тіла (поза спокою) з вагами й UV."""
    me = body.data
    faces = [p for p in me.polygons if all(v in keep for v in p.vertices)]
    used = sorted({v for p in faces for v in p.vertices})
    remap = {o: n for n, o in enumerate(used)}
    gm = bpy.data.meshes.new(name)
    gm.from_pydata([me.vertices[i].co.copy() for i in used], [],
                   [[remap[v] for v in p.vertices] for p in faces])
    uv_src = me.uv_layers.active.data
    uvl = gm.uv_layers.new(name="UVMap")
    k = 0
    for p in faces:
        for li in p.loop_indices:
            uvl.data[k].uv = uv_src[li].uv
            k += 1
    ob = bpy.data.objects.new(name, gm)
    bpy.context.scene.collection.objects.link(ob)
    names = [g.name for g in body.vertex_groups]
    vgs = {}
    for i in used:
        for g in me.vertices[i].groups:
            if g.weight <= 0.0:
                continue
            nm = names[g.group]
            vg = vgs.get(nm)
            if vg is None:
                vg = vgs[nm] = ob.vertex_groups.new(name=nm)
            vg.add([remap[i]], g.weight, "REPLACE")
    return ob


def _dominant_bm(ob, bm):
    names = [g.name for g in ob.vertex_groups]
    dl = bm.verts.layers.deform.verify()
    out = {}
    for v in bm.verts:
        best, bw = "", 0.0
        for gi, w in v[dl].items():
            if w > bw and gi < len(names):
                best, bw = names[gi], w
        out[v.index] = best
    return out


def _bisect(ob, cuts, merge=0.0065):
    """cuts: список (точка, нормаль, фільтр_вершини(co, домінантна_група)).
    Відрізає все з боку нормалі; ріже лише геометрію, що проходить фільтр."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for co, no, flt in cuts:
        bm.verts.ensure_lookup_table()
        bm.verts.index_update()
        dom = _dominant_bm(ob, bm)
        vs = [v for v in bm.verts if flt(v.co, dom[v.index])]
        vset = set(vs)
        es = [e for e in bm.edges if e.verts[0] in vset and e.verts[1] in vset]
        fs = [f for f in bm.faces if all(v in vset for v in f.verts)]
        bmesh.ops.bisect_plane(bm, geom=vs + es + fs, dist=1e-6, plane_co=Vector(co),
                               plane_no=Vector(no).normalized(), clear_outer=True,
                               clear_inner=False)
    # прибрати відірвані клапті: лишаємо найбільшу зв'язну частину
    bm.verts.ensure_lookup_table()
    seen, best = set(), []
    for v in bm.verts:
        if v in seen:
            continue
        comp, stack = [], [v]
        seen.add(v)
        while stack:
            a = stack.pop()
            comp.append(a)
            for e in a.link_edges:
                b = e.other_vert(a)
                if b not in seen:
                    seen.add(b)
                    stack.append(b)
        if len(comp) > len(best):
            best = comp
    keep = set(best)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v not in keep], context="VERTS")
    # нові вершини розрізу мають успадкувати ваги сусідів
    dl = bm.verts.layers.deform.verify()
    for _ in range(3):
        for v in bm.verts:
            if len(v[dl].items()) == 0:
                acc, cnt = {}, 0
                for e in v.link_edges:
                    o = e.other_vert(v)
                    it = o[dl].items()
                    if it:
                        cnt += 1
                        for gi, w in it:
                            acc[gi] = acc.get(gi, 0.0) + w
                for gi, w in acc.items():
                    v[dl][gi] = w / cnt
    # надто щільні ділянки сітки тіла (соски, пупок) дають важкі «вузли» тканини
    bm.verts.ensure_lookup_table()
    inner = [v for v in bm.verts if not v.is_boundary]
    bmesh.ops.remove_doubles(bm, verts=inner, dist=merge)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def _subdivide(ob, levels=1):
    m = ob.modifiers.new("Sub", "SUBSURF")
    m.levels = levels
    m.render_levels = levels
    m.subdivision_type = "CATMULL_CLARK"
    _active(ob)
    bpy.ops.object.modifier_apply(modifier=m.name)


def _geodesic(n, adj, sources):
    dist = [1e9] * n
    pq = []
    for s in sources:
        dist[s] = 0.0
        pq.append((0.0, s))
    heapq.heapify(pq)
    while pq:
        d, a = heapq.heappop(pq)
        if d > dist[a]:
            continue
        for b, w in adj[a]:
            nd = d + w
            if nd < dist[b]:
                dist[b] = nd
                heapq.heappush(pq, (nd, b))
    return dist


def _shape_pattern(ob, classes, region_off, grow_mask=None, coll_mask=None):
    """Розсунути викрійку від тіла, позначити резинки й групи для тканини.

    classes: список dict(name, pick(co)->bool для крайових вершин, band, off, pin,
                         rib_axis=(точка, напрям), ribs_per_m)
    region_off: функція (co, домінантна_група) -> базовий відступ.
    """
    me = ob.data
    n = len(me.vertices)
    co = [v.co.copy() for v in me.vertices]
    no = [v.normal.copy() for v in me.vertices]
    adj = [[] for _ in range(n)]
    ecount = {}
    for p in me.polygons:
        for k in p.edge_keys:
            ecount[k] = ecount.get(k, 0) + 1
    for (a, b) in me.edge_keys:
        w = (co[a] - co[b]).length
        adj[a].append((b, w))
        adj[b].append((a, w))
    boundary = {v for k, c in ecount.items() if c == 1 for v in k}
    names = [g.name for g in ob.vertex_groups]
    dom = []
    for v in me.vertices:
        best, bw = "", 0.0
        for g in v.groups:
            if g.weight > bw:
                best, bw = names[g.group], g.weight
        dom.append(best)

    off = [region_off(co[i], dom[i]) for i in range(n)]
    pin = [0.0] * n
    rib = [0.0] * n
    band = [0.0] * n
    ribvec = [(1.0, 0.0, 0.0)] * n
    unclassified = set(boundary)
    for c in classes:
        src = [i for i in boundary if c["pick"](co[i], dom[i])]
        unclassified -= set(src)
        if not src:
            print("cloth: no boundary for", c["name"])
            continue
        d = _geodesic(n, adj, src)
        P, A = Vector(c["rib_axis"][0]), Vector(c["rib_axis"][1]).normalized()
        ref = A.orthogonal().normalized()
        ref2 = A.cross(ref)
        circ = 0.0
        for i in src:
            for b, w in adj[i]:
                if b in boundary and d[b] == 0.0:
                    circ += w * 0.5
        nribs = max(8, int(round(circ * c.get("ribs_per_m", 260))))
        for i in range(n):
            f = _smoothstep(c["band"], c["band"] + 0.045, d[i])
            off[i] = c["off"] * (1 - f) + off[i] * f
            pv = c["pin"](co[i]) if callable(c["pin"]) else c["pin"]
            pw = pv * (1.0 - _smoothstep(c["band"] * 0.55, c["band"], d[i]))
            pin[i] = max(pin[i], pw)
            rb = 1.0 - _smoothstep(c["band"] - 0.007, c["band"] + 0.009, d[i])
            band[i] = max(band[i], 1.0 - _smoothstep(c["band"] * 0.7, c["band"] + 0.02, d[i]))
            if rb > 0.0:
                rib[i] = max(rib[i], rb)
                r = co[i] - P
                r = r - A * r.dot(A)
                ang = math.atan2(r.dot(ref2), r.dot(ref))
                ribvec[i] = (math.cos(ang), math.sin(ang), float(nribs))
        print("cloth: band %-8s verts %4d circumference %.2f m ribs %d"
              % (c["name"], len(src), circ, nribs))
    if unclassified:
        print("cloth: unclassified boundary verts:", len(unclassified))

    # згладити поле відступів
    for _ in range(4):
        new = off[:]
        for i in range(n):
            if adj[i]:
                new[i] = 0.5 * off[i] + 0.5 * sum(off[b] for b, _ in adj[i]) / len(adj[i])
        off = new
    # не дати протилежним поверхням (пахви, пах) проткнути одна одну
    bvh = BVHTree.FromPolygons([c.copy() for c in co], [tuple(p.vertices) for p in me.polygons])
    for i in range(n):
        hit = bvh.ray_cast(co[i] + no[i] * 0.003, no[i], off[i] * 2.6 + 0.01)
        if hit[0] is not None:
            off[i] = min(off[i], max(0.004, 0.42 * (hit[3] + 0.003)))
    for i in range(n):
        me.vertices[i].co = co[i] + no[i] * off[i]
    me.update()
    # легке згладжування вільної частини (прибрати м'язовий рельєф)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    free = [v for v in bm.verts if pin[v.index] < 0.05 and v.index not in boundary]
    for _ in range(3):
        bmesh.ops.smooth_vert(bm, verts=free, factor=0.5, use_axis_x=True,
                              use_axis_y=True, use_axis_z=True)
    bm.to_mesh(me)
    bm.free()
    me.update()

    vg_pin = ob.vertex_groups.new(name="_pin")
    vg_grow = ob.vertex_groups.new(name="_grow")
    for i in range(n):
        if pin[i] > 0.001:
            vg_pin.add([i], pin[i], "REPLACE")
        g = 1.0 - band[i]
        if grow_mask is not None:
            g *= grow_mask(co[i], dom[i])
        vg_grow.add([i], max(0.0, g), "REPLACE")
    # вершини цієї групи НЕ стикаються з колайдерами (так влаштований Blender)
    vg_coll = ob.vertex_groups.new(name="_nocoll")
    if coll_mask is not None:
        for i in range(n):
            if coll_mask(co[i], dom[i]) < 0.5:
                vg_coll.add([i], 1.0, "REPLACE")
    a1 = me.attributes.new("rib", "FLOAT", "POINT")
    a2 = me.attributes.new("ribvec", "FLOAT_VECTOR", "POINT")
    for i in range(n):
        a1.data[i].value = rib[i]
        a2.data[i].vector = ribvec[i]
    return dict(pin=pin)


def _add_cloth(ob, rig, P, quality, coll_quality, self_collision=True):
    ob.parent = rig
    a = ob.modifiers.new("Armature", "ARMATURE")
    a.object = rig
    c = ob.modifiers.new("Cloth", "CLOTH")
    s = c.settings
    s.quality = quality
    s.mass = P["mass"]
    s.tension_stiffness = P["tension"]
    s.compression_stiffness = P["compression"]
    s.shear_stiffness = P["shear"]
    s.bending_stiffness = P["bending"]
    s.tension_damping = 8.0
    s.compression_damping = 8.0
    s.shear_damping = 8.0
    s.bending_damping = 0.6
    s.air_damping = 2.0
    s.vertex_group_mass = "_pin"
    s.pin_stiffness = 1.0
    s.vertex_group_shrink = "_grow"
    s.shrink_min = P.get("elastic", 0.0)
    s.shrink_max = P["grow"]
    cs = c.collision_settings
    cs.use_collision = True
    cs.distance_min = P.get("distance", 0.0035)
    cs.collision_quality = coll_quality
    cs.friction = 12.0
    cs.use_self_collision = self_collision
    cs.vertex_group_object_collisions = "_nocoll"
    cs.self_distance_min = 0.003
    cs.self_friction = 8.0
    return c


def _box(name, center, size):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = size
    _active(ob)
    bpy.ops.object.transform_apply(scale=True)
    # дрібніша сітка — стабільніші зіткнення
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=8, use_grid_fill=True)
    bm.to_mesh(ob.data)
    bm.free()
    m = ob.modifiers.new("Collision", "COLLISION")
    ob.collision.thickness_outer = 0.002
    ob.collision.thickness_inner = 0.03
    ob.collision.cloth_friction = 15.0
    return ob


# --------------------------------------------------------------------------
# викрійки
# --------------------------------------------------------------------------
def _pattern_top(H, P, levels):
    body, rig, J = H["body"], H["rig"], H["joints"]
    B = rig.data.bones
    me = body.data
    dom = wardrobe.dominant(body)
    neck = J["neck"]
    keep = set()
    for v in me.vertices:
        g = dom[v.index]
        z = v.co.z
        if g.startswith(("wrist", "finger", "metacarpal")):
            # трохи кисті — буде відрізано площиною манжети
            side = g[-1]
            w = B["wrist." + side].head_local
            if (v.co - w).length < 0.05:
                keep.add(v.index)
            continue
        if g.startswith(("upperarm", "lowerarm", "shoulder", "clavicle")):
            keep.add(v.index)
            continue
        if g.startswith(("spine", "breast", "root", "pelvis", "upperleg", "neck01", "neck02")):
            if z > P["hem_z"] - 0.05 and z < neck.z + 0.07:
                keep.add(v.index)
    ob = _extract(body, keep, "Sim_Top")

    cuts = []
    # низ: горизонтальна площина
    cuts.append(((0, 0, P["hem_z"]), (0, 0, -1),
                 lambda co, g: g.startswith(("spine", "root", "pelvis", "upperleg"))))
    # горловина: похила площина (герой у позі спокою дивиться в −Y)
    t = math.radians(P["collar_tilt"])
    cuts.append(((neck.x, neck.y, neck.z + P["collar_drop"]),
                 (0, -math.sin(t), math.cos(t)),
                 lambda co, g: (Vector((co.x, co.y)) - Vector((neck.x, neck.y))).length < 0.13
                 and co.z > neck.z - 0.10))
    cuffs = {}
    for side in ("L", "R"):
        b = B["lowerarm02." + side]
        d = (b.tail_local - b.head_local).normalized()
        p0 = b.tail_local - d * P["cuff_back"]
        cuffs[side] = (p0.copy(), d.copy())
        cuts.append((p0, d, (lambda co, g, s=side: g.endswith("." + s)
                             and g.startswith(("lowerarm", "wrist", "finger", "metacarpal")))))
    _bisect(ob, cuts)
    _subdivide(ob, levels)

    def region_off(co, g):
        if g.startswith(("upperarm02", "lowerarm")):
            return P["off_sleeve"]
        if g.startswith(("upperarm01", "shoulder", "clavicle")):
            return 0.5 * (P["off_sleeve"] + P["off_torso"])
        # на плечах і верху спини тканина лежить ближче
        k = _smoothstep(neck.z - 0.16, neck.z - 0.04, co.z)
        return P["off_torso"] * (1 - 0.45 * k)

    t = math.radians(P["collar_tilt"])
    cn = Vector((0, -math.sin(t), math.cos(t)))
    cp = Vector((neck.x, neck.y, neck.z + P["collar_drop"]))
    classes = [
        dict(name="hem", pick=lambda co, g: abs(co.z - P["hem_z"]) < 0.004,
             band=P["band_hem"], off=P["off_hem"],
             # шкіра стегон при сіданні йде в складку — кріпимо низ лише до крижів
             pin=lambda co: P["pin_hem"] * _smoothstep(0.0, 0.06, co.y)
             * (1.0 - _smoothstep(0.05, 0.11, abs(co.x))),
             rib_axis=((0, 0, P["hem_z"]), (0, 0, 1)), ribs_per_m=230),
        dict(name="collar", pick=lambda co, g: abs((co - cp).dot(cn)) < 0.006 and co.z > neck.z - 0.09,
             band=P["band_collar"], off=P["off_collar"], pin=P["pin_collar"],
             rib_axis=(cp, cn), ribs_per_m=250),
    ]
    for side in ("L", "R"):
        p0, d = cuffs[side]
        classes.append(dict(
            name="cuff" + side,
            pick=(lambda co, g, p0=p0, d=d: abs((co - p0).dot(d)) < 0.005 and (co - p0).length < 0.08),
            band=P["band_cuff"], off=P["off_cuff"], pin=P["pin_cuff"],
            rib_axis=(p0, d), ribs_per_m=250))
    pits = []
    for side in ("l", "r"):
        sh = J[side + "-shoulder"]
        pits.append(Vector((sh.x * 0.9, sh.y + 0.005, sh.z - 0.08)))

    def coll_mask(co, g):
        for a in pits:
            if (co - a).length < P["armpit_r"]:
                return 0.0
        if g.startswith(("upperarm", "lowerarm", "shoulder", "clavicle")):
            return 1.0
        return 0.0 if (co.z < P["free_front_z"] and co.y < -0.02) else 1.0

    _shape_pattern(ob, classes, region_off, coll_mask=coll_mask)
    # згладжування результату: плечі сильніше (шкіра там деформується грудкувато)
    sm = ob.data.attributes.new("sm", "FLOAT", "POINT")
    rb = ob.data.attributes["rib"].data
    for v in ob.data.vertices:
        w = 0.34
        for side in ("l", "r"):
            sh = J[side + "-shoulder"]
            dd = (v.co - Vector((sh.x, sh.y, sh.z + 0.01))).length
            w = max(w, 1.0 - 0.66 * _smoothstep(0.07, 0.16, dd))
        sm.data[v.index].value = w * (1.0 - rb[v.index].value)
    _edge_stats(ob)
    return ob


def _edge_stats(ob):
    me = ob.data
    L = sorted((me.vertices[a].co - me.vertices[b].co).length for a, b in me.edge_keys)
    print("cloth: %s edges min %.1f mm, 5%% %.1f, median %.1f, max %.1f"
          % (ob.name, L[0] * 1000, L[len(L) // 20] * 1000, L[len(L) // 2] * 1000, L[-1] * 1000))


def _pattern_bottom(H, P, levels):
    body, rig, J = H["body"], H["rig"], H["joints"]
    me = body.data
    dom = wardrobe.dominant(body)
    keep = set()
    for v in me.vertices:
        g = dom[v.index]
        z = v.co.z
        if g.startswith(("upperarm", "lowerarm", "wrist", "finger", "metacarpal", "shoulder",
                         "clavicle", "breast")):
            continue
        if P["ankle_z"] - 0.04 < z < P["waist_z"] + 0.05:
            keep.add(v.index)
    ob = _extract(body, keep, "Sim_Trousers")
    cuts = [((0, 0, P["waist_z"]), (0, 0, 1), lambda co, g: co.z > P["waist_z"] - 0.08),
            ((0, 0, P["ankle_z"]), (0, 0, -1), lambda co, g: co.z < P["ankle_z"] + 0.08)]
    _bisect(ob, cuts)
    _subdivide(ob, levels)
    knee_z = J["l-knee"].z

    def region_off(co, g):
        # нижче коліна — пряма «труба», ширша за гомілку
        k = _smoothstep(P["ankle_z"], knee_z, co.z)
        o = P["off_ankle"] * (1 - k) + P["off_leg"] * k
        return o * (1 - 0.45 * _smoothstep(0.84, 0.92, co.z))

    classes = [
        dict(name="waist", pick=lambda co, g: abs(co.z - P["waist_z"]) < 0.004,
             band=P["band_waist"], off=P["off_waist"], pin=P["pin_waist"],
             rib_axis=((0, 0, P["waist_z"]), (0, 0, 1)), ribs_per_m=0.0),
    ]
    _shape_pattern(ob, classes, region_off)
    # на штанах рибани немає
    for d in ob.data.attributes["rib"].data:
        d.value = 0.0
    sm = ob.data.attributes.new("sm", "FLOAT", "POINT")
    for d in sm.data:
        d.value = 0.34
    return ob


# --------------------------------------------------------------------------
# симуляція
# --------------------------------------------------------------------------
def _simulate(H, sims, sim=SIM, use_desk=True, use_seat=True, log=True):
    rig, body = H["rig"], H["body"]
    sc = bpy.context.scene
    final = {}
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
        q = pb.rotation_quaternion.copy()
        if q.w < 0:
            q.negate()
        final[pb.name] = q
    ident = Quaternion((1, 0, 0, 0))

    def set_pose(t):
        for pb in rig.pose.bones:
            pb.rotation_quaternion = ident.slerp(final[pb.name], t)

    saved = [(m, m.show_viewport) for m in body.modifiers]
    for m in body.modifiers:
        if m.type != "ARMATURE":
            m.show_viewport = False
    # наскільки живіт у кінцевій позі виступає до краю стола
    bpy.context.view_layer.update()
    dg0 = bpy.context.evaluated_depsgraph_get()
    ev0 = body.evaluated_get(dg0)
    m0 = ev0.to_mesh()
    dom0 = wardrobe.dominant(body)
    belly_y = -9.0
    mw = body.matrix_world
    for i, v in enumerate(m0.vertices):
        if i < len(dom0) and dom0[i].startswith(("spine", "pelvis", "root", "breast")):
            p = mw @ v.co
            if DESK_TOP_Z - 0.10 < p.z < DESK_TOP_Z + 0.03 and abs(p.x) < 0.22:
                belly_y = max(belly_y, p.y)
    ev0.to_mesh_clear()
    col = body.modifiers.new("Collision", "COLLISION")
    body.collision.thickness_outer = 0.0025
    body.collision.thickness_inner = 0.02
    body.collision.cloth_friction = 12.0

    helpers = []
    desk = seat = None
    drop = 0.55
    if use_desk:
        # стільниця трохи нижча за справжню: рукав «лягає» на стіл, а не зависає.
        # Перед животом край колайдера відсунуто, щоб не затискати тканину.
        y0 = max(-0.35, min(-0.15, belly_y + 0.045))
        zc = DESK_TOP_Z - 0.008 - 0.02
        hw = 0.25
        helpers.append(_box("Sim_DeskC", (0, (y0 + 0.35) / 2, zc), (2 * hw, 0.35 - y0, 0.04)))
        for sx in (-1, 1):
            helpers.append(_box("Sim_DeskS", (sx * (hw + 0.75) / 2, 0, zc), (0.75 - hw, 0.7, 0.04)))
        print("cloth: belly front y=%.3f, desk collider edge y=%.3f" % (belly_y, y0))
    if use_seat:
        seat = _box("Sim_Seat", (0, -0.55, SEAT_Z - 0.004 - 0.02), (0.50, 0.50, 0.04))
        helpers.append(seat)
    base = {o: o.location.z for o in helpers}
    for o in helpers:
        o.location.z = base[o] - drop

    sc.frame_start = 1
    sc.frame_end = sim["end"]
    for ob, mod in sims:
        mod.point_cache.frame_start = 1
        mod.point_cache.frame_end = sim["end"]
    t0 = time.time()
    set_pose(0.0)
    sc.frame_set(1)
    for f in range(2, sim["end"] + 1):
        t = _smoothstep(0.0, 1.0, (f - 1) / float(sim["pose_frames"] - 1))
        set_pose(t)
        k = _smoothstep(sim["desk_from"], sim["desk_to"], f)
        for o in helpers:
            o.location.z = base[o] - drop * (1 - k)
        sc.frame_set(f)
        if log and f % 10 == 0:
            print("cloth: frame %d  %.0f s" % (f, time.time() - t0))
    set_pose(1.0)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    result = []
    for ob, mod in sims:
        ev = ob.evaluated_get(dg)
        m = ev.to_mesh()
        co = np.empty(len(m.vertices) * 3, dtype=np.float32)
        m.vertices.foreach_get("co", co)
        ev.to_mesh_clear()
        result.append(co.reshape(-1, 3))
    # прибирання
    for o in helpers:
        bpy.data.objects.remove(o)
    body.modifiers.remove(col)
    for m, sv in saved:
        m.show_viewport = sv
    for pb in rig.pose.bones:
        pb.rotation_quaternion = final[pb.name]
    bpy.context.view_layer.update()
    if log:
        print("cloth: simulated %d frames in %.0f s" % (sim["end"], time.time() - t0))
    return result


def _dump(ob, co):
    me = ob.data
    nl = len(me.loops)
    lv = np.empty(nl, dtype=np.int32)
    me.loops.foreach_get("vertex_index", lv)
    lt = np.empty(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("loop_total", lt)
    uv = np.empty(nl * 2, dtype=np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    rib = np.empty(len(me.vertices), dtype=np.float32)
    me.attributes["rib"].data.foreach_get("value", rib)
    rv = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.attributes["ribvec"].data.foreach_get("vector", rv)
    smw = np.empty(len(me.vertices), dtype=np.float32)
    me.attributes["sm"].data.foreach_get("value", smw)
    return dict(co=co.astype(np.float32), loop_verts=lv, loop_total=lt,
                uv=uv.reshape(-1, 2), rib=rib, ribvec=rv.reshape(-1, 3), sm=smw)


def _mesh_from(name, d, smooth_iters=4):
    me = bpy.data.meshes.new(name)
    nv, nl, nf = len(d["co"]), len(d["loop_verts"]), len(d["loop_total"])
    me.vertices.add(nv)
    me.loops.add(nl)
    me.polygons.add(nf)
    me.vertices.foreach_set("co", np.asarray(d["co"], dtype=np.float32).ravel())
    me.loops.foreach_set("vertex_index", np.asarray(d["loop_verts"], dtype=np.int32))
    starts = np.concatenate(([0], np.cumsum(d["loop_total"])[:-1])).astype(np.int32)
    me.polygons.foreach_set("loop_start", starts)
    me.update(calc_edges=True)
    me.validate()
    uvl = me.uv_layers.new(name="UVMap")
    uvl.data.foreach_set("uv", np.asarray(d["uv"], dtype=np.float32).ravel())
    a1 = me.attributes.new("rib", "FLOAT", "POINT")
    a1.data.foreach_set("value", np.asarray(d["rib"], dtype=np.float32))
    a2 = me.attributes.new("ribvec", "FLOAT_VECTOR", "POINT")
    a2.data.foreach_set("vector", np.asarray(d["ribvec"], dtype=np.float32).ravel())
    me.polygons.foreach_set("use_smooth", [True] * nf)
    me.update()
    if "sm" in d and smooth_iters > 0:
        smw = np.asarray(d["sm"])
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        for k in range(smooth_iters):
            vs = [v for v in bm.verts if smw[v.index] * smooth_iters >= k + 0.75 and not v.is_boundary]
            if vs:
                bmesh.ops.smooth_vert(bm, verts=vs, factor=0.5, use_axis_x=True,
                                      use_axis_y=True, use_axis_z=True)
        bm.to_mesh(me)
        bm.free()
        me.update()
    return me


# --------------------------------------------------------------------------
# матеріали
# --------------------------------------------------------------------------
def _add_rib(mat, strength=0.75, distance=0.0016):
    """Рибана: смуги вздовж кола резинки (атрибути rib, ribvec)."""
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    prev = bsdf.inputs["Normal"].links[0].from_socket if bsdf.inputs["Normal"].links else None
    a_m = nt.nodes.new("ShaderNodeAttribute"); a_m.attribute_name = "rib"
    a_v = nt.nodes.new("ShaderNodeAttribute"); a_v.attribute_name = "ribvec"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(a_v.outputs["Vector"], sep.inputs[0])
    at = nt.nodes.new("ShaderNodeMath"); at.operation = "ARCTAN2"
    nt.links.new(sep.outputs["Y"], at.inputs[0])
    nt.links.new(sep.outputs["X"], at.inputs[1])
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
    nt.links.new(at.outputs[0], mul.inputs[0])
    nt.links.new(sep.outputs["Z"], mul.inputs[1])
    sn = nt.nodes.new("ShaderNodeMath"); sn.operation = "SINE"
    nt.links.new(mul.outputs[0], sn.inputs[0])
    # м'якший профіль рубчика
    pw = nt.nodes.new("ShaderNodeMapRange")
    pw.inputs["From Min"].default_value = -1.0
    pw.inputs["From Max"].default_value = 1.0
    pw.interpolation_type = "SMOOTHSTEP"
    nt.links.new(sn.outputs[0], pw.inputs["Value"])
    msk = nt.nodes.new("ShaderNodeMath"); msk.operation = "MULTIPLY"
    nt.links.new(pw.outputs[0], msk.inputs[0])
    nt.links.new(a_m.outputs["Fac"], msk.inputs[1])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    nt.links.new(msk.outputs[0], bump.inputs["Height"])
    if prev is not None:
        nt.links.new(prev, bump.inputs["Normal"])
    nt.links.new(bump.outputs[0], bsdf.inputs["Normal"])
    # резинка трохи темніша у западинах
    bc = bsdf.inputs["Base Color"]
    if bc.links:
        src = bc.links[0].from_socket
        dk = nt.nodes.new("ShaderNodeMix"); dk.data_type = "RGBA"; dk.blend_type = "MULTIPLY"
        inv = nt.nodes.new("ShaderNodeMapRange")
        inv.inputs["To Min"].default_value = 0.22
        inv.inputs["To Max"].default_value = 0.0
        nt.links.new(msk.outputs[0], inv.inputs["Value"])
        # там, де rib=0, msk=0 → To Min; тому множимо на маску ще раз
        m2 = nt.nodes.new("ShaderNodeMath"); m2.operation = "MULTIPLY"
        nt.links.new(inv.outputs[0], m2.inputs[0])
        nt.links.new(a_m.outputs["Fac"], m2.inputs[1])
        nt.links.new(m2.outputs[0], dk.inputs["Factor"])
        nt.links.new(src, dk.inputs["A"])
        dk.inputs["B"].default_value = (0.55, 0.55, 0.55, 1)
        nt.links.new(dk.outputs["Result"], bc)
    return mat


def top_material(color):
    m = looks.fabric_material("Sweatshirt", color, heather=0.22, scale=1100.0,
                              sheen=0.6, bump=0.3, wrinkle=0.0)
    return _add_rib(m)


def bottom_material(color):
    return looks.fabric_material("Trousers", color, heather=0.3, scale=1400.0,
                                 sheen=0.2, bump=0.4, wrinkle=0.0)


# --------------------------------------------------------------------------
# головна функція
# --------------------------------------------------------------------------
def _key(H, quality, params):
    rig, body = H["rig"], H["body"]
    h = hashlib.sha1()
    h.update(VERSION.encode())
    h.update(json.dumps(params, sort_keys=True, default=str).encode())
    h.update(("%.3f" % quality).encode())
    for pb in rig.pose.bones:
        q = pb.rotation_quaternion
        if q.w < 0:
            q = -q
        h.update(("%s:%.3f,%.3f,%.3f,%.3f;" % (pb.name, q.w + 0.0, q.x + 0.0, q.y + 0.0, q.z + 0.0)).encode())
    h.update(str([round(x, 4) for row in rig.matrix_world for x in row]).encode())
    co = np.empty(len(body.data.vertices) * 3, dtype=np.float32)
    body.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    # форма тіла нижче шиї (зміни обличчя кеш не скидають)
    neck_z = H["joints"]["neck"].z
    sel = co[co[:, 2] < neck_z + 0.02]
    h.update(np.round(sel, 3).tobytes())
    print("cloth: key parts pose=%s body=%s" % (
        hashlib.sha1(str([[round(c, 3) for c in pb.rotation_quaternion] for pb in rig.pose.bones]).encode()).hexdigest()[:6],
        hashlib.sha1(np.round(sel, 3).tobytes()).hexdigest()[:6]))
    return h.hexdigest()[:16]


def _finish(name, data, rig, material, thickness, subsurf=2, smooth=4):
    me = _mesh_from(name, data, smooth)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = rig          # координати — у просторі арматури
    so = ob.modifiers.new("Solidify", "SOLIDIFY")
    so.thickness = thickness
    so.offset = 1.0
    so.use_rim = True
    ss = ob.modifiers.new("Subsurf", "SUBSURF")
    ss.levels = 1
    ss.render_levels = subsurf
    me.materials.append(material)
    return ob


def dress(H, cache_dir=CACHE_DIR, quality=1.0, top=None, bottom=None, sim=None,
          force=False, hide_body=True, smooth=4):
    """Одягнути героя. Повертає dict(top=obj, trousers=obj, cached=bool, seconds=float)."""
    Pt = dict(TOP); Pt.update(top or {})
    Pb = dict(BOTTOM); Pb.update(bottom or {})
    Ps = dict(SIM); Ps.update(sim or {})
    Ps["quality"] = max(4, int(round(Ps["quality"] * quality)))
    levels = 2 if quality >= 1.75 else 1
    rig, body = H["rig"], H["body"]
    bpy.context.view_layer.update()
    key = _key(H, quality, dict(top=Pt, bottom=Pb, sim=Ps, levels=levels))
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, "cloth_%s.npz" % key)
    t0 = time.time()
    cached = os.path.exists(path) and not force
    if cached:
        z = np.load(path)
        data = {p: {k[len(p) + 1:]: z[k] for k in z.files if k.startswith(p + "_")}
                for p in ("top", "bot")}
        print("cloth: cache hit", path)
    else:
        final = {pb.name: pb.rotation_quaternion.copy() for pb in rig.pose.bones}
        ob_t = _pattern_top(H, Pt, levels)
        ob_b = _pattern_bottom(H, Pb, levels)
        print("cloth: pattern verts top %d, trousers %d"
              % (len(ob_t.data.vertices), len(ob_b.data.vertices)))
        m_t = _add_cloth(ob_t, rig, Pt, Ps["quality"], Ps["coll_quality"])
        m_b = _add_cloth(ob_b, rig, Pb, Ps["quality"], Ps["coll_quality"])
        ob_b.modifiers.new("Collision", "COLLISION")
        ob_b.collision.thickness_outer = 0.003
        ob_b.collision.thickness_inner = 0.01
        ob_b.collision.cloth_friction = 10.0
        co_t, co_b = _simulate(H, [(ob_t, m_t), (ob_b, m_b)], Ps)
        data = dict(top=_dump(ob_t, co_t), bot=_dump(ob_b, co_b))
        bpy.data.objects.remove(ob_t)
        bpy.data.objects.remove(ob_b)
        for pb in rig.pose.bones:
            pb.rotation_quaternion = final[pb.name]
        bpy.context.scene.frame_set(1)
        bpy.context.view_layer.update()
        flat = {}
        for p, d in data.items():
            for k, v in d.items():
                flat[p + "_" + k] = v
        np.savez_compressed(path, **flat)
        print("cloth: cache saved", path)
    g_top = _finish("Hero_Sweatshirt", data["top"], rig, top_material(Pt["color"]),
                    Pt["thickness"], smooth=smooth)
    g_bot = _finish("Hero_Trousers", data["bot"], rig, bottom_material(Pb["color"]),
                    Pb["thickness"], smooth=smooth)
    if hide_body and "_hidden" not in body.vertex_groups:
        wardrobe.hide_under(body, covered_set(H, Pt, Pb), rings=2)
    return dict(top=g_top, trousers=g_bot, cached=cached, seconds=time.time() - t0,
                cache=path)


def covered_set(H, Pt=TOP, Pb=BOTTOM):
    """Вершини тіла, сховані під одягом (поза спокою)."""
    body, rig = H["body"], H["rig"]
    B = rig.data.bones
    dom = wardrobe.dominant(body)
    neck = H["joints"]["neck"]
    t = math.radians(Pt["collar_tilt"])
    cn = Vector((0, -math.sin(t), math.cos(t)))
    cp = Vector((neck.x, neck.y, neck.z + Pt["collar_drop"]))
    cuffs = {}
    for side in ("L", "R"):
        b = B["lowerarm02." + side]
        d = (b.tail_local - b.head_local).normalized()
        cuffs[side] = (b.tail_local - d * Pt["cuff_back"], d)
    out = set()
    for v in body.data.vertices:
        g = dom[v.index]
        co = v.co
        if g.startswith(("upperarm", "lowerarm", "shoulder", "clavicle")):
            side = g[-1]
            if side in cuffs:
                p0, d = cuffs[side]
                if (co - p0).dot(d) < -0.004:
                    out.add(v.index)
            else:
                out.add(v.index)
            continue
        if g.startswith(("wrist", "finger", "metacarpal", "head", "neck03", "foot", "toe")):
            continue
        if co.z < Pb["ankle_z"] + 0.004:
            continue
        if co.z > neck.z - 0.10 and (co - cp).dot(cn) > -0.004:
            continue
        out.add(v.index)
    return out
