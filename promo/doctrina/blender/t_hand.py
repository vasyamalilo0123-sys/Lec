"""Студія кисті: добір хвату телефона. Рендерить кілька ракурсів у позі спокою руки."""
import sys, math, json
sys.path.insert(0, "/home/user/Lec/promo/doctrina/blender")
import bpy
from mathutils import Vector, Matrix
import human, rigtools as rt
import grip

bpy.ops.wm.read_factory_settings(use_empty=True)
h = human.build_human(subsurf=1)
body, rig = h["body"], h["rig"]
for k in ("scalp", "lashes"):
    bpy.data.objects.remove(h[k])

skin = bpy.data.materials.new("skin")
skin.use_nodes = True
bs = skin.node_tree.nodes["Principled BSDF"]
bs.inputs["Base Color"].default_value = (0.8, 0.55, 0.45, 1)
bs.inputs["Roughness"].default_value = 0.5
body.data.materials.append(skin)

M, _thumb = grip.apply(rig, body, "R")

# макет телефона
bpy.ops.mesh.primitive_cube_add(size=1)
ph = bpy.context.active_object
ph.scale = (0.0715, 0.1467, 0.0078)
bpy.ops.object.transform_apply(scale=True)
pm = bpy.data.materials.new("ph"); pm.use_nodes = True
pb = pm.node_tree.nodes["Principled BSDF"]
pb.inputs["Base Color"].default_value = (0.02, 0.02, 0.025, 1)
ph.data.materials.append(pm)
sm = bpy.data.materials.new("scr"); sm.use_nodes = True
sb = sm.node_tree.nodes["Principled BSDF"]
sb.inputs["Base Color"].default_value = (0.1, 0.25, 0.6, 1)
sb.inputs["Emission Color"].default_value = (0.1, 0.25, 0.6, 1)
sb.inputs["Emission Strength"].default_value = 0.6
ph.data.materials.append(sm)
for p in ph.data.polygons:
    if p.normal.z > 0.9:
        p.material_index = 1
rt.parent_to_bone_keep(ph, rig, "wrist.R", M)

sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 20
sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 640, 640
w = bpy.data.worlds.new("w"); sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[1].default_value = 0.6
w.node_tree.nodes["Background"].inputs[0].default_value = (0.25, 0.25, 0.27, 1)
cd = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co
cd.lens = 70
ld = bpy.data.lights.new("k", "AREA"); ld.energy = 30; ld.size = 0.5
lo = bpy.data.objects.new("k", ld); sc.collection.objects.link(lo)

bpy.context.view_layer.update()
Mw = ph.matrix_world
c = Mw.translation
X, Y, Z = (Mw.to_3x3() @ Vector(v) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
views = {
    "front": (Z * 0.55 - Y * 0.12, Y),
    "back": (-Z * 0.55, Y),
    "left": (-X * 0.5 + Z * 0.2, Y),
    "right": (X * 0.5 + Z * 0.2, Y),
    "bottom": (-Y * 0.5 + Z * 0.25, Z),
}
want = sys.argv[1:] or list(views)
out = "/home/user/Lec/promo/doctrina/out/"
for name in want:
    offs, up = views[name]
    pos = c + offs
    d = (c - pos).normalized()
    # камера з заданим «верхом»
    zc = -d
    xc = up.cross(zc).normalized()
    yc = zc.cross(xc)
    R = Matrix((xc, yc, zc)).transposed()
    co.matrix_world = Matrix.Translation(pos) @ R.to_4x4()
    lo.matrix_world = Matrix.Translation(pos + yc * 0.3 + xc * 0.2) @ R.to_4x4()
    sc.render.filepath = out + "hand_%s.png" % name
    bpy.ops.render.render(write_still=True)
