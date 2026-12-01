"""Герой ролика: тіло з відкритих даних MakeHuman (CC0, репозиторій mpfb2).

Власний завантажувач: читає base.obj, цілі (targets), риг і ваги як дані —
код додатка MPFB не виконується.
"""
import bpy, gzip, json, math, os
from mathutils import Vector

DATA = os.environ.get(
    "MH_DATA", "/home/user/makehumancommunity/mpfb2/src/mpfb/data")


def _mh2bl(v):
    return Vector((v[0], -v[2], v[1])) * 0.1


def load_base():
    verts, uvs, faces, groups = [], [], [], {}
    cur = None
    with open(os.path.join(DATA, "3dobjs", "base.obj")) as f:
        for line in f:
            if line.startswith("v "):
                p = line.split()
                verts.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("vt "):
                p = line.split()
                uvs.append((float(p[1]), float(p[2])))
            elif line.startswith("g "):
                cur = line.split()[1]
                groups.setdefault(cur, set())
            elif line.startswith("f "):
                vi, ti = [], []
                for part in line.split()[1:]:
                    q = part.split("/")
                    vi.append(int(q[0]) - 1)
                    ti.append(int(q[1]) - 1 if len(q) > 1 and q[1] else 0)
                faces.append((vi, ti, cur))
                groups[cur].update(vi)
    return verts, uvs, faces, groups


def apply_target(verts, rel, w):
    path = os.path.join(DATA, "targets", rel + ".target.gz")
    with gzip.open(path, "rt") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            p = line.split()
            i = int(p[0])
            v = verts[i]
            verts[i] = (v[0] + w * float(p[1]), v[1] + w * float(p[2]),
                        v[2] + w * float(p[3]))


BODY_TARGETS = [
    ("macrodetails/caucasian-male-young", 1.0),
    ("macrodetails/universal-male-young-averagemuscle-averageweight", 0.74),
    ("macrodetails/universal-male-young-averagemuscle-minweight", 0.20),
    ("macrodetails/universal-male-young-maxmuscle-averageweight", 0.06),
    ("torso/torso-vshape-incr", 0.20),
    ("torso/measure-shoulder-dist-incr", 0.15),
]

# риси обличчя: молодше й тонше — овал, вилиці, акуратний ніс, більші очі
FACE_TARGETS = [
    ("head/head-age-decr", 0.22),
    ("head/head-oval", 0.25),
    ("head/head-fat-decr", 0.22),
    ("chin/chin-bones-incr", 0.18),
    ("chin/chin-prominent-incr", 0.15),
    ("cheek/l-cheek-bones-incr", 0.30), ("cheek/r-cheek-bones-incr", 0.30),
    ("cheek/l-cheek-volume-decr", 0.22), ("cheek/r-cheek-volume-decr", 0.22),
    ("nose/nose-scale-horiz-decr", 0.25),
    ("nose/nose-volume-decr", 0.20),
    ("nose/nose-point-up", 0.10),
    ("eyebrows/eyebrows-trans-down", 0.20),
    ("eyes/l-eye-scale-incr", 0.20), ("eyes/r-eye-scale-incr", 0.20),
    ("eyes/l-eye-height1-incr", 0.35), ("eyes/r-eye-height1-incr", 0.35),
    ("eyes/l-eye-height2-incr", 0.45), ("eyes/r-eye-height2-incr", 0.45),
    ("eyes/l-eye-height3-incr", 0.35), ("eyes/r-eye-height3-incr", 0.35),
    ("mouth/mouth-lowerlip-volume-incr", 0.25),
    ("mouth/mouth-upperlip-volume-incr", 0.15),
    ("neck/neck-scale-horiz-decr", 0.20),
]

# вираз: погляд униз (повіки трохи опущені), ледь помітна усмішка
EXPRESSION_TARGETS = [
    ("expression/units/caucasian/eye-left-closure", 0.10),
    ("expression/units/caucasian/eye-right-closure", 0.10),
    ("expression/units/caucasian/mouth-corner-puller", 0.12),
]

DEFAULT_TARGETS = BODY_TARGETS + FACE_TARGETS + EXPRESSION_TARGETS


def build_human(name="Hero", targets=None, subsurf=2):
    verts, uvs, faces, groups = load_base()
    for rel, w in (targets or DEFAULT_TARGETS):
        apply_target(verts, rel, w)

    def mean(idx):
        s = Vector((0, 0, 0))
        n = 0
        for i in idx:
            s += Vector(verts[i])
            n += 1
        return s / max(n, 1)

    ground = _mh2bl(mean(groups["joint-ground"])).z

    def P(v):
        q = _mh2bl(v)
        q.z -= ground
        return q

    # --- сітки: тіло, очі ---------------------------------------------------
    def make_mesh(obname, group_filter):
        fsel = [f for f in faces if group_filter(f[2])]
        used = sorted({i for f in fsel for i in f[0]})
        remap = {o: n for n, o in enumerate(used)}
        me = bpy.data.meshes.new(obname)
        me.from_pydata([P(verts[i]) for i in used], [],
                       [[remap[i] for i in f[0]] for f in fsel])
        uvl = me.uv_layers.new(name="UVMap")
        k = 0
        for f in fsel:
            for t in f[1]:
                uvl.data[k].uv = uvs[t]
                k += 1
        for p in me.polygons:
            p.use_smooth = True
        me.update()
        ob = bpy.data.objects.new(obname, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob, remap

    body, bmap = make_mesh(name + "_Body", lambda g: g == "body")
    eyes, emap = make_mesh(name + "_Eyes",
                           lambda g: g in ("helper-l-eye", "helper-r-eye"))
    scalp, smap = make_mesh(name + "_Scalp", lambda g: g == "helper-hair")
    lashes, lmap = make_mesh(name + "_Lashes",
                             lambda g: g and "eyelashes" in g)

    # --- риг ----------------------------------------------------------------
    with open(os.path.join(DATA, "rigs", "standard", "rig.default.json")) as f:
        rigdef = json.load(f)

    def pos(spec):
        st = spec.get("strategy")
        if st == "CUBE" and spec.get("cube_name") in groups:
            return P(mean(groups[spec["cube_name"]]))
        if st == "VERTEX":
            return P(verts[spec["vertex_index"]])
        if st == "MEAN":
            return P(mean(spec["vertex_indices"]))
        d = Vector(spec["default_position"])
        d.z -= ground
        return d

    arm = bpy.data.armatures.new(name + "_Rig")
    rig = bpy.data.objects.new(name + "_Rig", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    done = {}
    pending = dict(rigdef)
    while pending:
        progressed = False
        for bn in list(pending):
            b = pending[bn]
            par = b.get("parent") or None
            if par and par not in done:
                continue
            eb = arm.edit_bones.new(bn)
            eb.head = pos(b["head"])
            eb.tail = pos(b["tail"])
            eb.roll = b.get("roll", 0.0)
            if par:
                eb.parent = done[par]
                eb.use_connect = bool(b.get("use_connect", False))
            done[bn] = eb
            del pending[bn]
            progressed = True
        if not progressed:
            raise RuntimeError("rig parent cycle: %s" % list(pending)[:5])
    bpy.ops.object.mode_set(mode="OBJECT")

    with open(os.path.join(DATA, "rigs", "standard",
                           "weights.default.json")) as f:
        weights = json.load(f)["weights"]
    for ob, remap in ((body, bmap), (eyes, emap), (scalp, smap),
                      (lashes, lmap)):
        for bn, pairs in weights.items():
            sel = [(remap[i], w) for i, w in pairs if i in remap]
            if not sel:
                continue
            vg = ob.vertex_groups.new(name=bn)
            for i, w in sel:
                vg.add([i], w, "REPLACE")
        ob.parent = rig
        m = ob.modifiers.new("Armature", "ARMATURE")
        m.object = rig
    if subsurf:
        for ob in (body, eyes):
            s = ob.modifiers.new("Subsurf", "SUBSURF")
            s.levels = 1
            s.render_levels = subsurf

    for ob in (scalp, lashes):
        bpy.data.objects.remove(ob)
    joints = {g[6:]: P(mean(idx)) for g, idx in groups.items()
              if g.startswith("joint-")}
    return dict(body=body, eyes=eyes, rig=rig, body_map=bmap, joints=joints)
