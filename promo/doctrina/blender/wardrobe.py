"""Одяг і волосся героя: будуються з поверхні тіла."""
import bpy, math
from mathutils import Vector


def dominant(body):
    names = [g.name for g in body.vertex_groups]
    dom = []
    for v in body.data.vertices:
        best, bw = "", 0.0
        for g in v.groups:
            if g.weight > bw:
                best, bw = names[g.group], g.weight
        dom.append(best)
    return dom


def make_garment(body, rig, name, keep, offset=0.008, smooth=4, thickness=0.003,
                 material=None, subsurf=2):
    """keep: множина індексів вершин тіла. Повертає об'єкт одягу."""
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
    for p in gm.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, gm)
    bpy.context.scene.collection.objects.link(ob)
    names = [g.name for g in body.vertex_groups]
    vgs = {}
    for i in used:
        for g in me.vertices[i].groups:
            nm = names[g.group]
            vg = vgs.get(nm)
            if vg is None:
                vg = vgs[nm] = ob.vertex_groups.new(name=nm)
            vg.add([remap[i]], g.weight, "REPLACE")
    ob.parent = rig
    a = ob.modifiers.new("Armature", "ARMATURE"); a.object = rig
    d = ob.modifiers.new("Displace", "DISPLACE"); d.strength = offset; d.mid_level = 0.0
    if smooth:
        s = ob.modifiers.new("Smooth", "SMOOTH"); s.factor = 0.5; s.iterations = smooth
        d2 = ob.modifiers.new("Displace2", "DISPLACE"); d2.strength = offset * 0.5; d2.mid_level = 0.0
    so = ob.modifiers.new("Solidify", "SOLIDIFY"); so.thickness = thickness; so.offset = 1.0
    ss = ob.modifiers.new("Subsurf", "SUBSURF"); ss.levels = 1; ss.render_levels = subsurf
    if material:
        gm.materials.append(material)
    return ob


def hide_under(body, covered, rings=2):
    """Сховати вершини тіла під одягом (крім кількох кілець біля краю)."""
    me = body.data
    inner = set(covered)
    for _ in range(rings):
        edge = set()
        for e in me.edges:
            a, b = e.vertices
            if (a in inner) != (b in inner):
                edge.add(a if a in inner else b)
        inner -= edge
    vg = body.vertex_groups.new(name="_hidden")
    vg.add(list(inner), 1.0, "REPLACE")
    m = body.modifiers.new("Mask", "MASK")
    m.vertex_group = "_hidden"
    m.invert_vertex_group = True
    # маску — одразу після арматури, до згладжування
    while body.modifiers.find("Mask") > 1:
        with bpy.context.temp_override(object=body):
            bpy.ops.object.modifier_move_up(modifier="Mask")


def scalp_groups(body, joints):
    """Групи вершин: густина волосся (hair) і довжина (hair_len); брови (brow)."""
    me = body.data
    E = (joints["l-eye"] + joints["r-eye"]) / 2
    dom = dominant(body)
    hair = body.vertex_groups.new(name="hair")
    hlen = body.vertex_groups.new(name="hair_len")
    brow = body.vertex_groups.new(name="brow")

    def hl(yb):
        pts = [(-1.0, 0.070), (0.025, 0.070), (0.060, 0.045), (0.085, 0.030),
               (0.115, 0.012), (0.150, -0.045), (1.0, -0.060)]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= yb <= x1:
                t = (yb - x0) / (x1 - x0)
                return y0 + (y1 - y0) * t
        return 0.07

    for v in me.vertices:
        if dom[v.index] not in ("head", "neck03", "neck02") and not dom[v.index].startswith(("temporalis", "oculi")):
            continue
        p = v.co
        yb = p.y - E.y
        dz = p.z - E.z
        w = (dz - hl(yb)) / 0.008
        w = max(0.0, min(1.0, w))
        if w > 0:
            hair.add([v.index], w, "REPLACE")
            top = max(0.0, min(1.0, (dz - 0.075) / 0.04))
            hlen.add([v.index], 0.6 + 0.4 * top, "REPLACE")
        # брови: смуга над очима спереду
        ax = abs(p.x)
        if yb < 0.03 and 0.012 < ax < 0.058 and 0.016 < dz < 0.030:
            brow.add([v.index], 1.0, "REPLACE")


def add_hair(body, material_index, count=16000, length=0.03, children=16, seed=7):
    ps_mod = body.modifiers.new("Hair", "PARTICLE_SYSTEM")
    psys = body.particle_systems[-1]
    s = psys.settings
    s.type = "HAIR"
    s.count = count
    s.hair_length = length
    s.hair_step = 5
    s.emit_from = "FACE"
    s.use_modifier_stack = False
    s.normal_factor = 0.0075
    s.object_align_factor = (0.0, -0.0055, 0.001)
    s.factor_random = 0.0015
    s.length_random = 0.35
    s.material = material_index + 1
    s.child_type = "INTERPOLATED"
    s.child_percent = children
    s.rendered_child_count = children
    s.child_length = 1.0
    s.clump_factor = 0.35
    s.clump_shape = 0.2
    s.roughness_1 = 0.004
    s.roughness_1_size = 0.6
    s.roughness_2 = 0.004
    s.roughness_endpoint = 0.003
    s.root_radius = 0.045
    s.tip_radius = 0.02
    s.radius_scale = 0.0016
    s.effector_weights.gravity = 0.0
    psys.vertex_group_density = "hair"
    psys.vertex_group_length = "hair_len"
    psys.seed = seed
    return psys


def add_brows(body, material_index, seed=11):
    body.modifiers.new("Brows", "PARTICLE_SYSTEM")
    psys = body.particle_systems[-1]
    s = psys.settings
    s.type = "HAIR"
    s.count = 500
    s.hair_length = 0.006
    s.hair_step = 3
    s.emit_from = "FACE"
    s.normal_factor = 0.0012
    s.object_align_factor = (0.0, -0.0006, 0.0012)
    s.factor_random = 0.002
    s.length_random = 0.4
    s.material = material_index + 1
    s.child_type = "INTERPOLATED"
    s.child_percent = 6
    s.rendered_child_count = 6
    s.root_radius = 0.04
    s.tip_radius = 0.015
    s.radius_scale = 0.0012
    s.effector_weights.gravity = 0.0
    psys.vertex_group_density = "brow"
    psys.seed = seed
    return psys
