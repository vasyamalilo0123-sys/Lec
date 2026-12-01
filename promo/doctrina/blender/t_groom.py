"""Проби груму: голова зблизька з кількох ракурсів у двох схемах світла.
    <bpy-python> -I t_groom.py [ракурси через кому|all] [soft|cine|both] [розмір=800] [семпли=48] [quality=1.0]
Результат: ../out/groom_<світло>_<ракурс>.png
"""
import sys, math, time
sys.path.insert(0, "/home/user/Lec/promo/doctrina/blender")
import bpy
from mathutils import Vector, Matrix
import hero, groom, rigtools as rt

args = [a for a in sys.argv[1:] if not a.startswith("-")]
which = args[0] if len(args) > 0 else "all"
light = args[1] if len(args) > 1 else "both"
res = int(args[2]) if len(args) > 2 else 800
samples = int(args[3]) if len(args) > 3 else 48
quality = float(args[4]) if len(args) > 4 else 1.0

bpy.ops.wm.read_factory_settings(use_empty=True)
H = hero.build(subsurf=1, hair=False, garments=False)
t0 = time.time()
G = groom.add_groom(H, quality=quality)
print("groom time", round(time.time() - t0, 1), G["info"])
import os
for k in os.environ.get("GROOM_HIDE", "").split(","):
    if k in G:
        G[k].hide_render = True

rig = H["rig"]
pb = rig.pose.bones["head"]
Mw = rig.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted()   # спокій → світ
J = H["joints"]
E = (J["l-eye"] + J["r-eye"]) / 2
C = E + Vector((0.0, 0.075, 0.02))


def W(p):
    return Mw @ Vector(p)


def Wd(v):
    return (Mw.to_3x3() @ Vector(v))


sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = samples
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.03
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 8
sc.cycles.transparent_max_bounces = 12
sc.render.threads_mode = "FIXED"
sc.render.threads = 3
sc.render.resolution_x = sc.render.resolution_y = res
sc.view_settings.view_transform = "AgX"
try:
    sc.cycles_curves.subdivisions = 3
except Exception as e:
    print("curves settings:", e)
world = bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]

cd = bpy.data.cameras.new("c")
co = bpy.data.objects.new("c", cd)
sc.collection.objects.link(co)
sc.camera = co
cd.sensor_width = 36
cd.clip_start = 0.01


def area(name, pos, target, power, color, size):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = power
    ld.color = color
    ld.size = size
    ob = bpy.data.objects.new(name, ld)
    sc.collection.objects.link(ob)
    rt.look_at(ob, W(pos), W(target))
    return ob


lights = {}


def set_light(mode):
    for ob in lights.values():
        bpy.data.objects.remove(ob)
    lights.clear()
    if mode == "soft":
        bg.inputs[0].default_value = (0.32, 0.33, 0.36, 1)
        bg.inputs[1].default_value = 0.55
        sc.view_settings.exposure = 0.0
        lights["k"] = area("k", C + Vector((0.9, -1.3, 0.9)), C, 90, (1, 0.97, 0.93), 1.2)
        lights["f"] = area("f", C + Vector((-1.2, -0.6, 0.2)), C, 25, (0.9, 0.95, 1), 1.5)
        lights["b"] = area("b", C + Vector((-0.4, 1.2, 0.9)), C, 40, (1, 1, 1), 1.0)
    else:
        bg.inputs[0].default_value = (0.02, 0.025, 0.04, 1)
        bg.inputs[1].default_value = 0.25
        sc.view_settings.exposure = 0.3
        # тепла лампа збоку-спереду, холодний контровий ззаду
        lights["k"] = area("k", C + Vector((-0.75, -0.55, 0.15)), C, 22, (1.0, 0.66, 0.36), 0.35)
        lights["r"] = area("r", C + Vector((0.65, 0.95, 0.65)), C, 60, (0.45, 0.62, 1.0), 0.9)
        lights["s"] = area("s", C + Vector((0.05, -0.35, -0.3)), C, 1.2, (0.7, 0.85, 1.0), 0.12)


VIEWS = {
    "front": (C + Vector((0.0, -0.62, 0.02)), C, 85),
    "q34": (C + Vector((0.38, -0.50, 0.08)), C, 85),
    "side": (C + Vector((0.62, 0.0, 0.03)), C, 85),
    "sideR": (C + Vector((-0.62, -0.05, 0.03)), C, 85),
    "backtop": (C + Vector((-0.30, 0.42, 0.38)), C + Vector((0, 0, 0.01)), 85),
    "back": (C + Vector((0.12, 0.62, 0.06)), C, 85),
    "top": (C + Vector((0.0, -0.10, 0.62)), C + Vector((0, 0, 0.02)), 85),
    "brow": (E + Vector((0.07, -0.30, 0.03)), E + Vector((0.0, -0.03, 0.012)), 135),
    "jaw": (E + Vector((0.16, -0.30, -0.10)), E + Vector((0.01, -0.02, -0.075)), 120),
    "hairline": (C + Vector((0.12, -0.36, 0.14)), C + Vector((0.0, -0.07, 0.06)), 110),
}

out = "/home/user/Lec/promo/doctrina/out/"
names = list(VIEWS)[:7] if which == "all" else which.split(",")
modes = ["soft", "cine"] if light == "both" else [light]
for mode in modes:
    set_light(mode)
    for nm in names:
        pos, tgt, lens = VIEWS[nm]
        cd.lens = lens
        # камера у світі; «верх» кадру — верх голови
        p, t = W(pos), W(tgt)
        fwd = (t - p).normalized()
        upw = Wd((0, 0, 1)).normalized()
        if abs(fwd.dot(upw)) > 0.93:
            upw = Wd((0, 1, 0)).normalized()
        xc = fwd.cross(upw).normalized()
        yc = xc.cross(fwd)
        R = Matrix((xc, yc, -fwd)).transposed()
        co.matrix_world = Matrix.Translation(p) @ R.to_4x4()
        sc.render.filepath = out + "groom_%s_%s.png" % (mode, nm)
        t1 = time.time()
        bpy.ops.render.render(write_still=True)
        print("rendered", mode, nm, round(time.time() - t1, 1), "s")
