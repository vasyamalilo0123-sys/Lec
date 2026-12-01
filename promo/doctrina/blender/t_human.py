import sys, math
sys.path.insert(0, "/home/user/Lec/promo/doctrina/blender")
import bpy
from mathutils import Vector
import human

bpy.ops.wm.read_factory_settings(use_empty=True)
h = human.build_human()
body, rig = h["body"], h["rig"]
bpy.context.view_layer.update()
print("body verts", len(body.data.vertices), "dims", tuple(round(x, 3) for x in body.dimensions))
bb = [body.matrix_world @ Vector(c) for c in body.bound_box]
print("z range", min(v.z for v in bb), max(v.z for v in bb))
for bn in ("upperarm01.R", "lowerarm01.R", "wrist.R", "finger1-1.R", "finger2-1.R", "finger2-2.R", "head", "spine03", "upperleg01.R", "lowerleg01.R", "foot.R"):
    b = rig.data.bones[bn]
    print(bn, "head", tuple(round(x, 3) for x in b.head_local), "tail", tuple(round(x, 3) for x in b.tail_local),
          "x", tuple(round(x, 2) for x in b.x_axis), "z", tuple(round(x, 2) for x in b.z_axis))

mat = bpy.data.materials.new("clay")
body.data.materials.append(mat)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 24
sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 900, 700
w = bpy.data.worlds.new("w"); sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[1].default_value = 0.4
ld = bpy.data.lights.new("k", "AREA"); ld.energy = 600; ld.size = 2
lo = bpy.data.objects.new("k", ld); sc.collection.objects.link(lo)
lo.location = (2, -3, 3); lo.rotation_euler = (math.radians(55), 0, math.radians(30))
cd = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co


def look(cam, pos, target):
    cam.location = pos
    d = Vector(target) - Vector(pos)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


out = "/home/user/Lec/promo/doctrina/out/"
cd.lens = 50
look(co, (0.6, -4.2, 1.1), (0, 0, 0.9)); sc.render.filepath = out + "h_front.png"; bpy.ops.render.render(write_still=True)
cd.lens = 85
look(co, (-0.75, -0.9, 1.25), (-0.75, 0, 1.05)); sc.render.filepath = out + "h_hand.png"; bpy.ops.render.render(write_still=True)
look(co, (0.15, -1.1, 1.62), (0, 0, 1.6)); sc.render.filepath = out + "h_face.png"; bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath="/tmp/claude-0/-home-user-Lec/025caef0-b11d-5d8e-af2c-eb885e2d8f37/scratchpad/work/human_test.blend")
