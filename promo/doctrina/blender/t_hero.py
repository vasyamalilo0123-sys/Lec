"""Пробні рендери героя в позі за столом (нейтральне світло, без кімнати)."""
import sys, math
sys.path.insert(0, "/home/user/Lec/promo/doctrina/blender")
import bpy
from mathutils import Vector
import hero, rigtools as rt

bpy.ops.wm.read_factory_settings(use_empty=True)
H = hero.build(subsurf=1, quality=0.5)
sc = bpy.context.scene

# стіл-заглушка
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.72))
d = bpy.context.active_object; d.scale = (1.5, 0.7, 0.04)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.55, 0.44))
c = bpy.context.active_object; c.scale = (0.45, 0.45, 0.04)

sc.render.engine = "CYCLES"
sc.cycles.samples = 24
sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 800, 600
w = bpy.data.worlds.new("w"); sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[1].default_value = 0.5
w.node_tree.nodes["Background"].inputs[0].default_value = (0.3, 0.3, 0.33, 1)
ld = bpy.data.lights.new("k", "AREA"); ld.energy = 500; ld.size = 1.5
lo = bpy.data.objects.new("k", ld); sc.collection.objects.link(lo)
rt.look_at(lo, (1.5, -2.0, 2.4), (0, -0.3, 0.9))
cd = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co

ph = Vector(H["pose"]["phone_pos"])
views = {
    "side": ((2.3, -0.5, 1.0), (0, -0.35, 0.85), 50),
    "front34": ((-1.1, 1.3, 1.25), (0, -0.4, 0.95), 50),
    "ots": ((0.42, -1.05, 1.42), tuple(ph), 60),
    "back": ((-0.3, -2.2, 1.3), (0, -0.4, 0.9), 50),
    "hands": ((-0.25, 0.25, 1.15), tuple(ph), 85),
    "face": ((0.25, 0.45, 1.05), (0, -0.36, 1.2), 100),
    "head": ((0.9, -0.9, 1.5), (0, -0.4, 1.25), 110),
}
out = "/home/user/Lec/promo/doctrina/out/"
for name in (sys.argv[1:] or list(views)):
    pos, tgt, lens = views[name]
    cd.lens = lens
    rt.look_at(co, pos, tgt)
    sc.render.filepath = out + "hero_%s.png" % name
    bpy.ops.render.render(write_still=True)
