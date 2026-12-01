"""Спільні помічники для процедурної геометрії й матеріалів (Blender 5.x, Cycles)."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

# ----------------------------------------------------------------------------
# Об'єкти
# ----------------------------------------------------------------------------

_target_collection = None


def set_collection(col):
    global _target_collection
    _target_collection = col


def link(obj):
    col = _target_collection or bpy.context.scene.collection
    col.objects.link(obj)
    return obj


def new_obj(name, mesh, mat=None, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    if mat is not None and mesh is not None and hasattr(mesh, "materials"):
        if isinstance(mat, (list, tuple)):
            for m in mat:
                mesh.materials.append(m)
        else:
            mesh.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    link(obj)
    return obj


def empty(name, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_size = 0.05
    obj.location = loc
    obj.rotation_euler = rot
    if parent is not None:
        obj.parent = parent
    link(obj)
    return obj


def finish_mesh(bm, name, smooth=True, sharp_angle=40.0):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
        try:
            me.set_sharp_from_angle(angle=math.radians(sharp_angle))
        except Exception:
            pass
    me.update()
    return me


def weighted_normals(obj):
    try:
        m = obj.modifiers.new("WN", "WEIGHTED_NORMAL")
        m.keep_sharp = True
        m.weight = 100
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Геометрія
# ----------------------------------------------------------------------------

def rounded_rect(w, h, r, seg=12, cx=0.0, cy=0.0):
    """Контур прямокутника із заокругленими кутами, проти годинникової стрілки."""
    r = max(1e-6, min(r, w / 2 - 1e-6, h / 2 - 1e-6))
    pts = []
    corners = [
        (w / 2 - r, h / 2 - r, 0),
        (-w / 2 + r, h / 2 - r, 90),
        (-w / 2 + r, -h / 2 + r, 180),
        (w / 2 - r, -h / 2 + r, 270),
    ]
    for ox, oy, a0 in corners:
        for i in range(seg + 1):
            a = math.radians(a0 + 90.0 * i / seg)
            pts.append((cx + ox + r * math.cos(a), cy + oy + r * math.sin(a)))
    return pts


def circle_pts(r, seg=32, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(2 * math.pi * i / seg), cy + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]


def add_prism(bm, outline, z0, z1, mat_index=0, bevel_top=0.0, bevel_bottom=0.0, seg=3, cap_top=True, cap_bottom=True):
    """Призма з довільного опуклого контуру. Повертає (faces, top_face, bottom_face)."""
    n = len(outline)
    vb = [bm.verts.new((x, y, z0)) for x, y in outline]
    vt = [bm.verts.new((x, y, z1)) for x, y in outline]
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((vb[i], vb[j], vt[j], vt[i])))
    ft = fb = None
    if cap_top:
        ft = bm.faces.new(vt)
        faces.append(ft)
    if cap_bottom:
        fb = bm.faces.new(list(reversed(vb)))
        faces.append(fb)
    new_faces = set(faces)
    if bevel_top > 0 and ft is not None:
        res = bmesh.ops.bevel(bm, geom=list(ft.edges), offset=bevel_top, offset_type="OFFSET",
                              segments=seg, profile=0.5, affect="EDGES", clamp_overlap=True)
        new_faces.update(res["faces"])
    if bevel_bottom > 0 and fb is not None:
        res = bmesh.ops.bevel(bm, geom=list(fb.edges), offset=bevel_bottom, offset_type="OFFSET",
                              segments=seg, profile=0.5, affect="EDGES", clamp_overlap=True)
        new_faces.update(res["faces"])
    out = [f for f in new_faces if f.is_valid]
    for f in out:
        f.material_index = mat_index
    return out


def add_box(bm, size, center=(0, 0, 0), bevel=0.0, seg=2, mat_index=0, matrix=None):
    """Паралелепіпед із фаскою на всіх ребрах, доданий у спільний bmesh."""
    sx, sy, sz = size
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    faces = set()
    for v in verts:
        faces.update(v.link_faces)
    if bevel > 0:
        edges = set()
        for v in verts:
            edges.update(v.link_edges)
        b = min(bevel, 0.49 * min(sx, sy, sz))
        r = bmesh.ops.bevel(bm, geom=list(edges), offset=b, offset_type="OFFSET",
                            segments=seg, profile=0.5, affect="EDGES", clamp_overlap=True)
        faces = set(f for f in faces if f.is_valid)
        faces.update(r["faces"])
        verts = set()
        for f in faces:
            verts.update(f.verts)
    faces = [f for f in faces if f.is_valid]
    vs = set()
    for f in faces:
        f.material_index = mat_index
        vs.update(f.verts)
    M = Matrix.Translation(Vector(center))
    if matrix is not None:
        M = matrix @ M
    bmesh.ops.transform(bm, matrix=M, verts=list(vs))
    return faces


def box_obj(name, size, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.002, seg=2, mat=None, parent=None):
    bm = bmesh.new()
    add_box(bm, size, bevel=bevel, seg=seg)
    me = finish_mesh(bm, name)
    return new_obj(name, me, mat, loc, rot, parent)


def add_cylinder(bm, r, z0, z1, seg=32, center=(0, 0), bevel_top=0.0, bevel_bottom=0.0, mat_index=0, r_top=None):
    """Циліндр/зрізаний конус уздовж Z."""
    cx, cy = center
    rt = r if r_top is None else r_top
    vb = [bm.verts.new((cx + r * math.cos(2 * math.pi * i / seg), cy + r * math.sin(2 * math.pi * i / seg), z0)) for i in range(seg)]
    vt = [bm.verts.new((cx + rt * math.cos(2 * math.pi * i / seg), cy + rt * math.sin(2 * math.pi * i / seg), z1)) for i in range(seg)]
    faces = []
    for i in range(seg):
        j = (i + 1) % seg
        faces.append(bm.faces.new((vb[i], vb[j], vt[j], vt[i])))
    ft = bm.faces.new(vt)
    fb = bm.faces.new(list(reversed(vb)))
    new_faces = set(faces + [ft, fb])
    if bevel_top > 0:
        res = bmesh.ops.bevel(bm, geom=list(ft.edges), offset=bevel_top, offset_type="OFFSET", segments=2, profile=0.5, affect="EDGES")
        new_faces.update(res["faces"])
    if bevel_bottom > 0:
        res = bmesh.ops.bevel(bm, geom=list(fb.edges), offset=bevel_bottom, offset_type="OFFSET", segments=2, profile=0.5, affect="EDGES")
        new_faces.update(res["faces"])
    out = [f for f in new_faces if f.is_valid]
    for f in out:
        f.material_index = mat_index
    return out


def cyl_obj(name, r, h, loc=(0, 0, 0), rot=(0, 0, 0), seg=32, bevel=0.0, mat=None, parent=None, r_top=None):
    """Циліндр, основа в локальному z=0, верх у z=h."""
    bm = bmesh.new()
    add_cylinder(bm, r, 0.0, h, seg=seg, bevel_top=bevel, bevel_bottom=bevel, r_top=r_top)
    me = finish_mesh(bm, name)
    return new_obj(name, me, mat, loc, rot, parent)


def tube_between(name, p0, p1, r, seg=16, mat=None, parent=None, bevel=0.0):
    """Циліндр між двома точками."""
    p0 = Vector(p0)
    p1 = Vector(p1)
    d = p1 - p0
    obj = cyl_obj(name, r, d.length, seg=seg, bevel=bevel, mat=mat, parent=parent)
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    obj.location = p0
    return obj


def lathe(bm, profile, seg=48, mat_index=0):
    """Тіло обертання довкола Z з профілю [(r, z), ...]. r=0 на кінцях закриває."""
    rings = []
    for r, z in profile:
        if r <= 1e-7:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z)) for i in range(seg)])
    faces = []
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                faces.append(bm.faces.new((a[0], b[j], b[i])))
            elif len(b) == 1:
                faces.append(bm.faces.new((a[i], a[j], b[0])))
            else:
                faces.append(bm.faces.new((a[i], a[j], b[j], b[i])))
    for f in faces:
        f.material_index = mat_index
    return faces


# ----------------------------------------------------------------------------
# Матеріали
# ----------------------------------------------------------------------------

def new_mat(name):
    """Порожній матеріал з вузлами: повертає (mat, nodes, links, output)."""
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    return mat, nt.nodes, nt.links, out


def principled(name, color=(0.8, 0.8, 0.8), rough=0.5, metallic=0.0, **extra):
    """Простий Principled-матеріал. extra: ключі — назви входів."""
    mat, nodes, links, out = new_mat(name)
    p = nodes.new("ShaderNodeBsdfPrincipled")
    p.name = "Principled"
    p.inputs["Base Color"].default_value = (*color, 1.0)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metallic
    for k, v in extra.items():
        key = k.replace("_", " ")
        if key in p.inputs:
            sock = p.inputs[key]
            try:
                sock.default_value = v
            except Exception:
                sock.default_value = (*v, 1.0)
    links.new(p.outputs["BSDF"], out.inputs["Surface"])
    return mat


def get_principled(mat):
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def add_noise_bump(mat, scale=200.0, strength=0.05, detail=3.0, distance=0.001, coord="Object", stretch=(1, 1, 1)):
    """Додає шумовий рельєф до Principled-матеріалу."""
    nt = mat.node_tree
    p = get_principled(mat)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = stretch
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = strength
    bp.inputs["Distance"].default_value = distance
    nt.links.new(tc.outputs[coord], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    return nz, bp


def ramp(nodes, stops, interp="LINEAR"):
    """ColorRamp зі списку [(pos, (r,g,b)), ...]."""
    cr = nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.interpolation = interp
    els = cr.color_ramp.elements
    while len(els) > 1:
        els.remove(els[-1])
    els[0].position = stops[0][0]
    els[0].color = (*stops[0][1], 1.0)
    for pos, col in stops[1:]:
        e = els.new(pos)
        e.color = (*col, 1.0)
    return cr


def wood_material(name, dark=(0.06, 0.03, 0.015), mid=(0.17, 0.09, 0.042), light=(0.27, 0.155, 0.075),
                  grain_axis="X", scale=1.0, rough=0.42, coat=0.15, planks=None, bump=0.12):
    """Процедурне дерево. grain_axis — уздовж якої локальної осі йдуть волокна.
    planks=(length, width) — розкладка дощок (для підлоги)."""
    mat, nodes, links, out = new_mat(name)
    p = nodes.new("ShaderNodeBsdfPrincipled")
    p.name = "Principled"
    tc = nodes.new("ShaderNodeTexCoord")
    base_vec = tc.outputs["Object"]

    plank_val = None
    plank_gap = None
    if planks:
        length, width = planks
        # Brick-текстура дає дошки: щоб дошки були довгі вздовж волокон, повертаємо координати
        mpb = nodes.new("ShaderNodeMapping")
        if grain_axis == "Y":
            mpb.inputs["Rotation"].default_value = (0, 0, math.radians(90))
        links.new(base_vec, mpb.inputs["Vector"])
        br = nodes.new("ShaderNodeTexBrick")
        br.offset = 0.37
        br.inputs["Scale"].default_value = 1.0
        br.inputs["Brick Width"].default_value = length
        br.inputs["Row Height"].default_value = width
        br.inputs["Mortar Size"].default_value = 0.0012
        br.inputs["Mortar Smooth"].default_value = 0.4
        br.inputs["Color1"].default_value = (0, 0, 0, 1)
        br.inputs["Color2"].default_value = (1, 1, 1, 1)
        br.inputs["Mortar"].default_value = (0.5, 0.5, 0.5, 1)
        links.new(mpb.outputs["Vector"], br.inputs["Vector"])
        sep = nodes.new("ShaderNodeSeparateColor")
        links.new(br.outputs["Color"], sep.inputs["Color"])
        plank_val = sep.outputs["Red"]
        plank_gap = br.outputs["Fac"]

    mp = nodes.new("ShaderNodeMapping")
    s_long, s_cross = 0.9 * scale, 9.0 * scale
    if grain_axis == "X":
        mp.inputs["Scale"].default_value = (s_long, s_cross, s_cross)
    elif grain_axis == "Y":
        mp.inputs["Scale"].default_value = (s_cross, s_long, s_cross)
    else:
        mp.inputs["Scale"].default_value = (s_cross, s_cross, s_long)
    if plank_val is not None:
        # зсув малюнка для кожної дошки
        mul = nodes.new("ShaderNodeVectorMath")
        mul.operation = "SCALE"
        comb = nodes.new("ShaderNodeCombineXYZ")
        comb.inputs[0].default_value = 13.7
        comb.inputs[1].default_value = 7.3
        comb.inputs[2].default_value = 3.1
        links.new(comb.outputs[0], mul.inputs[0])
        links.new(plank_val, mul.inputs["Scale"])
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        links.new(base_vec, add.inputs[0])
        links.new(mul.outputs[0], add.inputs[1])
        links.new(add.outputs[0], mp.inputs["Vector"])
    else:
        links.new(base_vec, mp.inputs["Vector"])

    # довгі пасма волокон (шум, сильно витягнутий уздовж волокон)
    n1 = nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 1.35
    n1.inputs["Detail"].default_value = 5.0
    n1.inputs["Roughness"].default_value = 0.6
    n1.inputs["Distortion"].default_value = 0.9
    links.new(mp.outputs["Vector"], n1.inputs["Vector"])
    # річні кільця: широкі хвилі, сильно спотворені
    wv = nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "Y" if grain_axis == "X" else "X"
    wv.wave_profile = "SIN"
    wv.inputs["Scale"].default_value = 0.42
    wv.inputs["Distortion"].default_value = 9.0
    wv.inputs["Detail"].default_value = 4.0
    wv.inputs["Detail Scale"].default_value = 0.8
    wv.inputs["Detail Roughness"].default_value = 0.65
    links.new(mp.outputs["Vector"], wv.inputs["Vector"])
    # дрібні волокна й пори
    n2 = nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 34.0
    n2.inputs["Detail"].default_value = 6.0
    n2.inputs["Roughness"].default_value = 0.7
    links.new(mp.outputs["Vector"], n2.inputs["Vector"])

    mix1 = nodes.new("ShaderNodeMath")
    mix1.operation = "MULTIPLY_ADD"
    mix1.inputs[1].default_value = 0.13
    links.new(wv.outputs["Fac"], mix1.inputs[0])
    m2 = nodes.new("ShaderNodeMath")
    m2.operation = "MULTIPLY"
    m2.inputs[1].default_value = 0.64
    links.new(n1.outputs["Fac"], m2.inputs[0])
    links.new(m2.outputs[0], mix1.inputs[2])
    m3 = nodes.new("ShaderNodeMath")
    m3.operation = "MULTIPLY_ADD"
    m3.inputs[1].default_value = 0.27
    links.new(n2.outputs["Fac"], m3.inputs[0])
    links.new(mix1.outputs[0], m3.inputs[2])
    val = m3.outputs[0]
    if plank_val is not None:
        m4 = nodes.new("ShaderNodeMath")
        m4.operation = "MULTIPLY_ADD"
        m4.inputs[1].default_value = 0.28
        links.new(plank_val, m4.inputs[0])
        links.new(val, m4.inputs[2])
        val = m4.outputs[0]

    cr = ramp(nodes, [(0.32, dark), (0.52, mid), (0.74, light)])
    links.new(val, cr.inputs["Fac"])
    col_out = cr.outputs["Color"]
    if plank_gap is not None:
        mx = nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.inputs["B"].default_value = (dark[0] * 0.25, dark[1] * 0.25, dark[2] * 0.25, 1)
        links.new(plank_gap, mx.inputs["Factor"])
        links.new(col_out, mx.inputs["A"])
        col_out = mx.outputs["Result"]
    links.new(col_out, p.inputs["Base Color"])

    # шорсткість трохи гуляє
    mr = nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = rough - 0.08
    mr.inputs["To Max"].default_value = rough + 0.12
    links.new(n2.outputs["Fac"], mr.inputs["Value"])
    links.new(mr.outputs["Result"], p.inputs["Roughness"])
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Coat Roughness"].default_value = 0.25

    bp = nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = bump
    bp.inputs["Distance"].default_value = 0.0006
    hsum = nodes.new("ShaderNodeMath")
    hsum.operation = "ADD"
    links.new(n2.outputs["Fac"], hsum.inputs[0])
    if plank_gap is not None:
        neg = nodes.new("ShaderNodeMath")
        neg.operation = "MULTIPLY"
        neg.inputs[1].default_value = -4.0
        links.new(plank_gap, neg.inputs[0])
        links.new(neg.outputs[0], hsum.inputs[1])
    else:
        hsum.inputs[1].default_value = 0.0
    links.new(hsum.outputs[0], bp.inputs["Height"])
    links.new(bp.outputs["Normal"], p.inputs["Normal"])
    links.new(p.outputs["BSDF"], out.inputs["Surface"])
    return mat
