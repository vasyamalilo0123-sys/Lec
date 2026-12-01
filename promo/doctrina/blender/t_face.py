"""Обличчя зблизька в позі спокою: форма, шкіра, очі."""
import sys, math, os
sys.path.insert(0, "/home/user/Lec/promo/doctrina/blender")
import bpy
from mathutils import Vector
import human, looks, wardrobe, rigtools as rt

bpy.ops.wm.read_factory_settings(use_empty=True)
h = human.build_human(subsurf=2)
body, eyes, rig, J = h["body"], h["eyes"], h["rig"], h["joints"]
looks.paint_body_attributes(body, J)
body.data.materials.append(looks.skin_material(os.path.join(human.DATA, "textures")))
rad = looks.paint_eye_attributes(eyes, J)
eyes.data.materials.append(looks.eye_material(rad))
body.data.materials.append(looks.hair_material())
wardrobe.scalp_groups(body, J)
looks.paint_scalp_attribute(body)
if "nohair" not in sys.argv:
    wardrobe.add_hair(body, 1, count=12000)
    wardrobe.add_brows(body, 1)

sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 40
sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 560, 560
sc.render.threads_mode = "FIXED"; sc.render.threads = 2
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
w = bpy.data.worlds.new("w"); sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[1].default_value = 0.05
w.node_tree.nodes["Background"].inputs[0].default_value = (0.3, 0.35, 0.5, 1)
E = (J["l-eye"] + J["r-eye"]) / 2
def light(name, pos, power, color, size):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = power; ld.color = color; ld.size = size
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo)
    rt.look_at(lo, pos, E)
light("key", E + Vector((0.7, -0.9, 0.35)), 14, (1.0, 0.86, 0.72), 0.7)
light("rim", E + Vector((-0.8, 0.9, 0.5)), 30, (0.5, 0.65, 1.0), 0.5)
light("fill", E + Vector((-0.9, -0.8, -0.1)), 2.5, (0.7, 0.8, 1.0), 1.0)
cd = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co
cd.lens = 85
views = {"front": (0.0, -0.75, 0.0), "q": (0.48, -0.60, 0.02), "side": (0.78, -0.05, 0.0), "low": (0.25, -0.62, -0.28)}
T = E + Vector((0, 0.03, -0.02))
out = "/home/user/Lec/promo/doctrina/out/"
names = [a for a in sys.argv[1:] if a in views] or list(views)
for nm in names:
    rt.look_at(co, T + Vector(views[nm]), T)
    sc.render.filepath = out + "face_%s.png" % nm
    bpy.ops.render.render(write_still=True)
