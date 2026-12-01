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


def paint_body_attributes(body, joints):
    """Атрибути вершин для шкіри: складки суглобів пальців, кінчики пальців,
    губи/брови рахуються в шейдері з цих масок."""
    me = body.data
    names = [g.name for g in body.vertex_groups]
    crease = me.attributes.new("crease", "FLOAT", "POINT")
    tipa = me.attributes.new("tips", "FLOAT", "POINT")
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


def skin_material(nail_mask_path=None):
    m, nt = _nt("Skin")
    out = _n(nt, "ShaderNodeOutputMaterial")
    p = _n(nt, "ShaderNodeBsdfPrincipled")
    nt.links.new(p.outputs[0], out.inputs[0])
    geo = _n(nt, "ShaderNodeNewGeometry")
    tc = _n(nt, "ShaderNodeTexCoord")
    # великі плями тону
    n1 = _n(nt, "ShaderNodeTexNoise", ins={"Scale": 14.0, "Detail": 3.0, "Roughness": 0.6})
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
    # дрібна «зернистість» шкіри
    n2 = _n(nt, "ShaderNodeTexNoise", ins={"Scale": 420.0, "Detail": 2.0, "Roughness": 0.7})
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])
    base = (0.62, 0.40, 0.30, 1)
    warm = (0.66, 0.36, 0.27, 1)
    red = (0.70, 0.30, 0.24, 1)
    mix1 = _n(nt, "ShaderNodeMix", data_type="RGBA", ins={"A": base, "B": warm})
    nt.links.new(n1.outputs["Fac"], mix1.inputs["Factor"])
    # кінчики пальців і суглоби — рожевіші
    a_tip = _n(nt, "ShaderNodeAttribute", attribute_name="tips")
    a_cr = _n(nt, "ShaderNodeAttribute", attribute_name="crease")
    addm = _n(nt, "ShaderNodeMath", operation="MAXIMUM")
    nt.links.new(a_tip.outputs["Fac"], addm.inputs[0])
    nt.links.new(a_cr.outputs["Fac"], addm.inputs[1])
    sc = _n(nt, "ShaderNodeMath", operation="MULTIPLY", ins={1: 0.55})
    nt.links.new(addm.outputs[0], sc.inputs[0])
    mix2 = _n(nt, "ShaderNodeMix", data_type="RGBA", ins={"B": red})
    nt.links.new(mix1.outputs["Result"], mix2.inputs["A"])
    nt.links.new(sc.outputs[0], mix2.inputs["Factor"])
    col = mix2.outputs["Result"]
    rough = None
    if nail_mask_path:
        img = bpy.data.images.load(nail_mask_path)
        img.colorspace_settings.name = "Non-Color"
        it = _n(nt, "ShaderNodeTexImage", image=img)
        nail = (0.74, 0.50, 0.44, 1)
        mix3 = _n(nt, "ShaderNodeMix", data_type="RGBA", ins={"B": nail})
        nt.links.new(col, mix3.inputs["A"])
        nt.links.new(it.outputs["Color"], mix3.inputs["Factor"])
        col = mix3.outputs["Result"]
        rr = _n(nt, "ShaderNodeMapRange", ins={"To Min": 0.46, "To Max": 0.22})
        nt.links.new(it.outputs["Color"], rr.inputs["Value"])
        rough = rr.outputs[0]
    nt.links.new(col, p.inputs["Base Color"])
    if rough:
        nt.links.new(rough, p.inputs["Roughness"])
    else:
        p.inputs["Roughness"].default_value = 0.46
    p.inputs["Subsurface Weight"].default_value = 1.0
    p.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.18)
    p.inputs["Subsurface Scale"].default_value = 0.006
    p.subsurface_method = "RANDOM_WALK_SKIN"
    p.inputs["Specular IOR Level"].default_value = 0.42
    p.inputs["Coat Weight"].default_value = 0.04
    # рельєф: пори + складки на суглобах
    wave = _n(nt, "ShaderNodeTexNoise", ins={"Scale": 260.0, "Detail": 1.0})
    mp = _n(nt, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 0.12, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], wave.inputs["Vector"])
    crm = _n(nt, "ShaderNodeMath", operation="MULTIPLY")
    nt.links.new(wave.outputs["Fac"], crm.inputs[0])
    nt.links.new(a_cr.outputs["Fac"], crm.inputs[1])
    crs = _n(nt, "ShaderNodeMath", operation="MULTIPLY", ins={1: 1.6})
    nt.links.new(crm.outputs[0], crs.inputs[0])
    hsum = _n(nt, "ShaderNodeMath", operation="ADD")
    nt.links.new(n2.outputs["Fac"], hsum.inputs[0])
    nt.links.new(crs.outputs[0], hsum.inputs[1])
    bump = _n(nt, "ShaderNodeBump", ins={"Strength": 0.22, "Distance": 0.0006})
    nt.links.new(hsum.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], p.inputs["Normal"])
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


def eye_material(radius, iris=(0.16, 0.10, 0.05)):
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
    e = cr.elements.new(0.215); e.color = (iris[0] * 1.6, iris[1] * 1.5, iris[2] * 1.3, 1)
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
