"""Матеріали героя: шкіра, очі, волосся, тканина. Усе процедурне."""
import bpy, math
from mathutils import Vector


def _nt(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return m, nt


def _n(nt, typ, **kw):
    n = nt.nodes.new(typ)
    for k, v in kw.items():
        if k in ("ins",):
            for ik, iv in v.items():
                n.inputs[ik].default_value = iv
        else:
            setattr(n, k, v)
    return n


def _smooth(x, a, b):
    if a == b:
        return 1.0 if x >= b else 0.0
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def paint_body_attributes(body, joints):
    """Атрибути вершин для шкіри (у позі спокою, герой дивиться в −Y):
    crease — складки суглобів пальців, tips — кінчики пальців,
    beard — зона щетини, tzone — лоб/ніс (більше блиску), scalp — під волоссям."""
    me = body.data
    names = [g.name for g in body.vertex_groups]
    crease = me.attributes.new("crease", "FLOAT", "POINT")
    tipa = me.attributes.new("tips", "FLOAT", "POINT")
    beard = me.attributes.new("beard", "FLOAT", "POINT")
    tzone = me.attributes.new("tzone", "FLOAT", "POINT")
    blush = me.attributes.new("blush", "FLOAT", "POINT")
    me.attributes.new("scalp", "FLOAT", "POINT")
    E = (joints["l-eye"] + joints["r-eye"]) / 2
    # орієнтири обличчя
    head_idx = set()
    for v in me.vertices:
        for g in v.groups:
            nm = names[g.group]
            if g.weight > 0.3 and (nm in ("head", "jaw") or nm.startswith(
                    ("oris", "levator", "risorius", "special", "temporalis", "oculi",
                     "orbicularis"))):
                head_idx.add(v.index)
    mid = [me.vertices[i].co for i in head_idx if abs(me.vertices[i].co.x) < 0.008]
    nose_tip = min((p for p in mid if E.z - 0.07 < p.z < E.z - 0.01), key=lambda p: p.y)
    chin = min((p for p in mid if p.y < E.y + 0.03), key=lambda p: p.z)
    nose_base_z = nose_tip.z - 0.014
    info = dict(nose_tip=nose_tip.copy(), chin=chin.copy(), eye=E.copy())
    for v in me.vertices:
        w = {}
        for g in v.groups:
            nm = names[g.group]
            if nm.startswith("finger") or nm.startswith("metacarpal") or nm.startswith("wrist"):
                w[nm] = g.weight
        c, t = 0.0, 0.0
        ks = sorted(w.items(), key=lambda kv: -kv[1])
        if len(ks) >= 2:
            c = min(1.0, 4.0 * ks[0][1] * ks[1][1])
        for nm, ww in w.items():
            if nm.startswith("finger") and nm[8] == "3":
                t = max(t, ww)
        crease.data[v.index].value = c
        tipa.data[v.index].value = t
        bw, tw, rw = 0.0, 0.0, 0.0
        p = v.co
        if v.index in head_idx or (abs(p.x) < 0.09 and chin.z - 0.05 < p.z < E.z + 0.12
                                   and p.y < E.y + 0.14):
            yb = p.y - E.y                       # 0 біля очей, росте до потилиці
            # верхня межа щетини: від основи носа спереду до мочки вуха
            lim = nose_base_z - 0.25 * max(0.0, yb - 0.01)
            up = _smooth(lim - p.z, 0.0, 0.012)
            # бакенбарди перед вухом
            side = _smooth(yb, 0.075, 0.09) * (1 - _smooth(yb, 0.105, 0.118)) * \
                _smooth(E.z + 0.005 - p.z, 0.0, 0.02)
            front = 1 - _smooth(yb, 0.095, 0.115)
            low = _smooth(p.z - (chin.z - 0.045), 0.0, 0.03)     # згасання на шиї
            bw = max(up * front * low, side * low)
            # T-зона: лоб і спинка носа
            dx = abs(p.x)
            fore = _smooth(p.z - (E.z + 0.02), 0.0, 0.02) * (1 - _smooth(dx, 0.035, 0.06)) * \
                (1 - _smooth(yb, 0.02, 0.05))
            nose = (1 - _smooth(dx, 0.012, 0.022)) * _smooth(p.z - (nose_tip.z - 0.012), 0.0, 0.01) * \
                (1 - _smooth(p.z - E.z, 0.0, 0.02)) * (1 - _smooth(yb, -0.005, 0.01))
            tw = max(fore, nose)
            # рум'янець: щоки, крила й кінчик носа, підборіддя
            cz = (p.z - (E.z - 0.045)) / 0.028
            cx = (dx - 0.042) / 0.026
            cheek = max(0.0, 1 - (cz * cz + cx * cx)) * (1 - _smooth(yb, 0.01, 0.05))
            tip = max(0.0, 1 - ((p - nose_tip).length / 0.022) ** 2)
            rw = min(1.0, max(cheek, tip * 0.8))
        beard.data[v.index].value = bw
        tzone.data[v.index].value = tw
        blush.data[v.index].value = rw
    return info


def paint_scalp_attribute(body):
    me = body.data
    a = me.attributes.get("scalp") or me.attributes.new("scalp", "FLOAT", "POINT")
    vg = body.vertex_groups.get("hair")
    if not vg:
        return
    gi = vg.index
    for v in me.vertices:
        w = 0.0
        for g in v.groups:
            if g.group == gi:
                w = g.weight
        a.data[v.index].value = w


def skin_material(mask_dir=None):
    """Шкіра: підповерхневе розсіювання, плями тону, пори, маски губ/вух/повік/нігтів."""
    import os
    m, nt = _nt("Skin")
    L = nt.links
    out = _n(nt, "ShaderNodeOutputMaterial")
    p = _n(nt, "ShaderNodeBsdfPrincipled")
    L.new(p.outputs[0], out.inputs[0])
    tc = _n(nt, "ShaderNodeTexCoord")

    def attr(name):
        return _n(nt, "ShaderNodeAttribute", attribute_name=name).outputs["Fac"]

    def mask(fn):
        if not mask_dir:
            return None
        path = os.path.join(mask_dir, fn)
        if not os.path.exists(path):
            return None
        img = bpy.data.images.load(path, check_existing=True)
        img.colorspace_settings.name = "Non-Color"
        return _n(nt, "ShaderNodeTexImage", image=img).outputs["Color"]

    def mixc(a, b, fac):
        mx = _n(nt, "ShaderNodeMix", data_type="RGBA")
        for sock, val in ((mx.inputs["A"], a), (mx.inputs["B"], b), (mx.inputs["Factor"], fac)):
            if hasattr(val, "links"):
                L.new(val, sock)
            else:
                sock.default_value = val
        return mx.outputs["Result"]

    def math(op, a, b=None):
        n = _n(nt, "ShaderNodeMath", operation=op)
        for i, val in enumerate((a, b)):
            if val is None:
                continue
            if hasattr(val, "links"):
                L.new(val, n.inputs[i])
            else:
                n.inputs[i].default_value = val
        return n.outputs[0]

    # тон: великі плями + середні + ластовиння
    n1 = _n(nt, "ShaderNodeTexNoise", ins={"Scale": 11.0, "Detail": 3.0, "Roughness": 0.6})
    L.new(tc.outputs["Object"], n1.inputs["Vector"])
    n1b = _n(nt, "ShaderNodeTexNoise", ins={"Scale": 95.0, "Detail": 4.0, "Roughness": 0.7})
    L.new(tc.outputs["Object"], n1b.inputs["Vector"])
    base = (0.520, 0.335, 0.250, 1)
    warm = (0.565, 0.305, 0.225, 1)
    col = mixc(base, warm, n1.outputs["Fac"])
    mott = math("MULTIPLY", math("SUBTRACT", n1b.outputs["Fac"], 0.5), 0.5)
    col = mixc(col, (0.50, 0.27, 0.21, 1), math("MAXIMUM", mott, 0.0))
    # дрібні темні цятки (родимки/ластовиння)
    vor = _n(nt, "ShaderNodeTexVoronoi", ins={"Scale": 190.0, "Randomness": 1.0})
    L.new(tc.outputs["Object"], vor.inputs["Vector"])
    spots = math("MULTIPLY", math("LESS_THAN", vor.outputs["Distance"], 0.055),
                 math("GREATER_THAN", n1b.outputs["Fac"], 0.60))
    col = mixc(col, (0.36, 0.22, 0.17, 1), math("MULTIPLY", spots, 0.45))
    # рожевіші зони: кінчики пальців, суглоби, вуха, повіки
    pink = math("MULTIPLY", math("MAXIMUM", attr("tips"), attr("crease")), 0.5)
    ears = mask("mpfb_ears.jpg")
    if ears:
        pink = math("MAXIMUM", pink, math("MULTIPLY", ears, 0.55))
    lids = mask("mpfb_eyelids.jpg")
    if lids:
        pink = math("MAXIMUM", pink, math("MULTIPLY", lids, 0.30))
    col = mixc(col, (0.66, 0.29, 0.24, 1), pink)
    col = mixc(col, (0.62, 0.27, 0.225, 1), math("MULTIPLY", attr("blush"), 0.6))
    col = mixc(col, (0.60, 0.43, 0.30, 1), math("MULTIPLY", attr("tzone"), 0.25))
    # тінь щетини й шкіра під волоссям
    col = mixc(col, (0.30, 0.25, 0.24, 1), math("MULTIPLY", attr("beard"), 0.30))
    col = mixc(col, (0.10, 0.075, 0.06, 1), math("MULTIPLY", attr("scalp"), 0.75))
    rough = math("SUBTRACT", 0.47, math("MULTIPLY", attr("tzone"), 0.13))
    rough = math("ADD", rough, math("MULTIPLY", math("SUBTRACT", n1b.outputs["Fac"], 0.5), 0.16))
    lips = mask("mpfb_lips.jpg")
    if lips:
        col = mixc(col, (0.50, 0.19, 0.18, 1), math("MULTIPLY", lips, 0.95))
        rough = math("SUBTRACT", rough, math("MULTIPLY", lips, 0.16))
    nails = mask("mpfb_fingernails.jpg")
    if nails:
        col = mixc(col, (0.70, 0.47, 0.42, 1), nails)
        rough = math("SUBTRACT", rough, math("MULTIPLY", nails, 0.26))
    L.new(col, p.inputs["Base Color"])
    L.new(rough, p.inputs["Roughness"])
    p.subsurface_method = "RANDOM_WALK_SKIN"
    p.inputs["Subsurface Weight"].default_value = 1.0
    p.inputs["Subsurface Radius"].default_value = (1.0, 0.36, 0.20)
    p.inputs["Subsurface Scale"].default_value = 0.0035
    p.inputs["Subsurface Anisotropy"].default_value = 0.8
    p.inputs["IOR"].default_value = 1.4
    p.inputs["Specular IOR Level"].default_value = 0.45
    p.inputs["Coat Weight"].default_value = 0.06
    p.inputs["Coat Roughness"].default_value = 0.28
    p.inputs["Sheen Weight"].default_value = 0.08
    # рельєф: пори (комірки ~0.35 мм), дрібний шум, складки на суглобах
    pores = _n(nt, "ShaderNodeTexVoronoi", ins={"Scale": 2600.0, "Randomness": 1.0})
    L.new(tc.outputs["Object"], pores.inputs["Vector"])
    fine = _n(nt, "ShaderNodeTexNoise", ins={"Scale": 520.0, "Detail": 3.0, "Roughness": 0.7})
    L.new(tc.outputs["Object"], fine.inputs["Vector"])
    mp = _n(nt, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 0.12, 1.0)
    L.new(tc.outputs["UV"], mp.inputs["Vector"])
    wave = _n(nt, "ShaderNodeTexNoise", ins={"Scale": 260.0, "Detail": 1.0})
    L.new(mp.outputs[0], wave.inputs["Vector"])
    crs = math("MULTIPLY", math("MULTIPLY", wave.outputs["Fac"], attr("crease")), 1.8)
    midn = _n(nt, "ShaderNodeTexNoise", ins={"Scale": 140.0, "Detail": 3.0, "Roughness": 0.65})
    L.new(tc.outputs["Object"], midn.inputs["Vector"])
    hsum = math("ADD", math("ADD", math("MULTIPLY", pores.outputs["Distance"], 0.9),
                            math("MULTIPLY", fine.outputs["Fac"], 0.8)), crs)
    hsum = math("ADD", hsum, math("MULTIPLY", midn.outputs["Fac"], 1.4))
    bump = _n(nt, "ShaderNodeBump", ins={"Strength": 0.42, "Distance": 0.0009})
    L.new(hsum, bump.inputs["Height"])
    L.new(bump.outputs[0], p.inputs["Normal"])
    return m


def paint_eye_attributes(eyes, joints):
    me = eyes.data
    a = me.attributes.new("eyeco", "FLOAT_VECTOR", "POINT")
    cl, cr = joints["l-eye"], joints["r-eye"]
    # радіус — за розкидом вершин
    for v in me.vertices:
        c = cl if (v.co - cl).length < (v.co - cr).length else cr
        a.data[v.index].vector = (v.co - c)
    rad = max((v.co - cl).length for v in me.vertices
              if (v.co - cl).length < (v.co - cr).length)
    return rad


def eye_material(radius, iris=(0.045, 0.024, 0.012)):
    m, nt = _nt("Eye")
    out = _n(nt, "ShaderNodeOutputMaterial")
    p = _n(nt, "ShaderNodeBsdfPrincipled")
    nt.links.new(p.outputs[0], out.inputs[0])
    at = _n(nt, "ShaderNodeAttribute", attribute_name="eyeco", attribute_type="GEOMETRY")
    sep = _n(nt, "ShaderNodeSeparateXYZ")
    nt.links.new(at.outputs["Vector"], sep.inputs[0])
    comb = _n(nt, "ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["X"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
    ln = _n(nt, "ShaderNodeVectorMath", operation="LENGTH")
    nt.links.new(comb.outputs[0], ln.inputs[0])
    rr = _n(nt, "ShaderNodeMath", operation="DIVIDE", ins={1: radius})
    nt.links.new(ln.outputs["Value"], rr.inputs[0])
    # спереду (y<0) — райдужка
    front = _n(nt, "ShaderNodeMath", operation="LESS_THAN", ins={1: 0.0})
    nt.links.new(sep.outputs["Y"], front.inputs[0])
    ramp = _n(nt, "ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.0, 0.0, 0.0, 1)
    e = cr.elements.new(0.19); e.color = (0.0, 0.0, 0.0, 1)
    e = cr.elements.new(0.215); e.color = (iris[0] * 1.9, iris[1] * 1.7, iris[2] * 1.4, 1)
    e = cr.elements.new(0.40); e.color = (iris[0], iris[1], iris[2], 1)
    e = cr.elements.new(0.45); e.color = (0.02, 0.015, 0.01, 1)
    cr.elements[-1].position = 0.48
    cr.elements[-1].color = (0.62, 0.58, 0.55, 1)
    nt.links.new(rr.outputs[0], ramp.inputs["Fac"])
    scl = _n(nt, "ShaderNodeRGB")
    scl.outputs[0].default_value = (0.62, 0.58, 0.55, 1)
    mx = _n(nt, "ShaderNodeMix", data_type="RGBA")
    nt.links.new(front.outputs[0], mx.inputs["Factor"])
    nt.links.new(scl.outputs[0], mx.inputs["A"])
    nt.links.new(ramp.outputs["Color"], mx.inputs["B"])
    nt.links.new(mx.outputs["Result"], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.06
    p.inputs["Coat Weight"].default_value = 1.0
    p.inputs["Coat Roughness"].default_value = 0.02
    p.inputs["Subsurface Weight"].default_value = 0.25
    p.inputs["Subsurface Scale"].default_value = 0.002
    return m


def fabric_material(name, color, heather=0.35, scale=900.0, sheen=0.5, bump=0.35,
                    wrinkle=0.6):
    m, nt = _nt(name)
    out = _n(nt, "ShaderNodeOutputMaterial")
    p = _n(nt, "ShaderNodeBsdfPrincipled")
    nt.links.new(p.outputs[0], out.inputs[0])
    tc = _n(nt, "ShaderNodeTexCoord")
    # меланж: дрібний шум кольору
    n1 = _n(nt, "ShaderNodeTexNoise", ins={"Scale": scale, "Detail": 2.0, "Roughness": 0.8})
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
    dark = tuple(c * (1 - heather) for c in color) + (1,)
    lite = tuple(min(1, c * (1 + heather)) for c in color) + (1,)
    mx = _n(nt, "ShaderNodeMix", data_type="RGBA", ins={"A": dark, "B": lite})
    nt.links.new(n1.outputs["Fac"], mx.inputs["Factor"])
    nt.links.new(mx.outputs["Result"], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.92
    p.inputs["Sheen Weight"].default_value = sheen
    p.inputs["Sheen Roughness"].default_value = 0.45
    p.inputs["Specular IOR Level"].default_value = 0.15
    # плетіння (дрібне) + складки (великі)
    wv = _n(nt, "ShaderNodeTexWave", ins={"Scale": scale * 0.55, "Distortion": 0.4})
    nt.links.new(tc.outputs["UV"], wv.inputs["Vector"])
    w2 = _n(nt, "ShaderNodeTexNoise", ins={"Scale": 9.0, "Detail": 4.0, "Roughness": 0.55,
                                            "Distortion": 1.2})
    mp = _n(nt, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 0.35)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], w2.inputs["Vector"])
    b1 = _n(nt, "ShaderNodeBump", ins={"Strength": bump, "Distance": 0.0004})
    nt.links.new(wv.outputs["Fac"], b1.inputs["Height"])
    b2 = _n(nt, "ShaderNodeBump", ins={"Strength": wrinkle, "Distance": 0.012})
    nt.links.new(w2.outputs["Fac"], b2.inputs["Height"])
    nt.links.new(b1.outputs[0], b2.inputs["Normal"])
    nt.links.new(b2.outputs[0], p.inputs["Normal"])
    return m


def hair_material(name="Hair", melanin=0.9, redness=0.2):
    m, nt = _nt(name)
    out = _n(nt, "ShaderNodeOutputMaterial")
    h = _n(nt, "ShaderNodeBsdfHairPrincipled")
    h.parametrization = "MELANIN"
    h.inputs["Melanin"].default_value = melanin
    h.inputs["Melanin Redness"].default_value = redness
    h.inputs["Roughness"].default_value = 0.35
    h.inputs["Radial Roughness"].default_value = 0.4
    h.inputs["Random Color"].default_value = 0.15
    nt.links.new(h.outputs[0], out.inputs[0])
    return m
