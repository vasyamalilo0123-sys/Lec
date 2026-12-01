"""Пробні рендери одягу з симуляцією тканини.
    <bpy-python> -I t_cloth.py [ракурси через кому|all] [семпли] [force]
Результат: ../out/cloth_<ракурс>.png
"""
import sys, math, time
sys.path.insert(0, "/home/user/Lec/promo/doctrina/blender")
import bpy
from mathutils import Vector
import hero, rigtools as rt, cloth

args = [a for a in sys.argv[1:] if not a.startswith("-")]
which = args[0] if args else "all"
samples = int(args[1]) if len(args) > 1 else 36
force = len(args) > 2 and args[2] == "force"

bpy.ops.wm.read_factory_settings(use_empty=True)
H = hero.build(subsurf=1, hair=False, garments=False)
t0 = time.time()
out = cloth.dress(H, force=force)
print("dress: %.0f s, cached=%s" % (time.time() - t0, out["cached"]))
sc = bpy.context.scene

# стіл і стілець — заглушки
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.72))
d = bpy.context.active_object; d.scale = (1.5, 0.7, 0.04)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.55, 0.44))
c = bpy.context.active_object; c.scale = (0.45, 0.45, 0.04)
gm = bpy.data.materials.new("grey"); gm.use_nodes = True
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.25, 0.22, 0.2, 1)
d.data.materials.append(gm); c.data.materials.append(gm)

sc.render.engine = "CYCLES"
sc.cycles.samples = samples
sc.cycles.use_denoising = True
sc.render.threads_mode = "FIXED"
sc.render.threads = 3
sc.render.resolution_x, sc.render.resolution_y = 800, 600
w = bpy.data.worlds.new("w"); sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[1].default_value = 0.25
w.node_tree.nodes["Background"].inputs[0].default_value = (0.3, 0.3, 0.33, 1)
ld = bpy.data.lights.new("k", "AREA"); ld.energy = 420; ld.size = 0.8
lo = bpy.data.objects.new("k", ld); sc.collection.objects.link(lo)
cd = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co

ph = Vector(H["pose"]["phone_pos"])
# (камера, ціль, фокусна, лампа)
views = {
    "back": ((-1.2, -1.6, 1.4), (0.1, -0.05, 1.0), 45, (-2.2, -0.4, 2.0)),
    "side": ((2.2, -0.55, 1.05), (0, -0.4, 0.9), 55, (1.2, -2.2, 2.0)),
    "front": ((-0.9, 1.25, 1.25), (0, -0.4, 0.98), 55, (-2.2, 0.6, 1.9)),
    "cuff": ((0.42, 0.22, 1.12), (0.13, -0.08, 0.90), 80, (1.2, 0.2, 1.6)),
    "rear": ((0.35, -2.1, 1.25), (0, -0.45, 0.92), 55, (2.0, -1.6, 1.9)),
    "lap": ((0.9, -1.1, 1.3), (0.0, -0.42, 0.62), 50, (1.8, -0.2, 1.8)),
}
outp = "/home/user/Lec/promo/doctrina/out/"
for name in (list(views) if which == "all" else which.split(",")):
    pos, tgt, lens, lamp = views[name]
    cd.lens = lens
    rt.look_at(co, pos, tgt)
    rt.look_at(lo, lamp, (0, -0.4, 1.0))
    sc.render.filepath = outp + "cloth_%s.png" % name
    bpy.ops.render.render(write_still=True)
    print("saved", name)
