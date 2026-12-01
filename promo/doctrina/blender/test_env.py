"""Пробні рендери оточення й телефона.
    <bpy-python> test_env.py [wide|macro|window|all] [samples]
Результат: ../out/env_<shot>.png
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy
from mathutils import Vector

import env as envmod
import phone as phonemod

OUT = os.path.normpath(os.path.join(HERE, "..", "out"))
TEX = os.path.normpath(os.path.join(HERE, "..", "tex"))


def setup_render(res=(960, 540), samples=96, exposure=-1.6):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.03
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception as e:
        print("denoiser:", e)
    sc.cycles.max_bounces = 6
    sc.cycles.diffuse_bounces = 3
    sc.cycles.glossy_bounces = 4
    sc.cycles.transparent_max_bounces = 8
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.cycles.sample_clamp_indirect = 8.0
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 3
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    sc.view_settings.exposure = exposure
    sc.render.image_settings.file_format = "PNG"
    return sc


def camera(name, loc, target, lens=35, fstop=2.0, focus=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.clip_start = 0.01
    cd.clip_end = 1000
    ob = bpy.data.objects.new(name, cd)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cd.dof.focus_distance = (Vector(focus if focus else target) - Vector(loc)).length
    return ob


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    which = args[0] if args else "all"
    samples = int(args[1]) if len(args) > 1 else 96

    bpy.ops.wm.read_factory_settings(use_empty=True)
    if bpy.context.scene.world is None:
        bpy.context.scene.world = bpy.data.worlds.new("World")
    sc = setup_render(samples=samples)
    env = envmod.build_env()
    ph = phonemod.build_phone(os.path.join(TEX, "screen_placeholder.png"))
    ph.location = (0.03, -0.12, 0.74 + 0.0039 + 0.0021)   # лежить на столі (блок камер трохи піднімає)
    ph.rotation_euler = (0, 0, math.radians(-12))

    shots = {
        # загальний план з боку героя
        "wide": dict(loc=(0.75, -1.55, 1.42), target=(0.05, 0.25, 0.98), lens=28, fstop=4.0),
        # макро телефона на столі
        "macro": dict(loc=(0.16, -0.36, 0.86), target=(0.03, -0.12, 0.745), lens=60, fstop=2.8),
        # крізь стіл на вікно: боке міста
        "window": dict(loc=(-0.25, -0.62, 0.93), target=(0.30, 0.20, 0.86), lens=50, fstop=1.6,
                       focus=(0.03, -0.12, 0.75)),
        # тильний бік телефона
        "back": None,
        # діагностика реквізиту (з додатковим м'яким світлом згори)
        "propsL": dict(loc=(-0.30, -0.75, 1.25), target=(-0.42, 0.02, 0.80), lens=40, fstop=11),
        "propsR": dict(loc=(0.30, -0.75, 1.25), target=(0.42, 0.02, 0.78), lens=40, fstop=11),
    }
    if which.startswith("props"):
        ld = bpy.data.lights.new("TestFill", "AREA")
        ld.size = 1.5
        ld.energy = 120
        lo = bpy.data.objects.new("TestFill", ld)
        bpy.context.scene.collection.objects.link(lo)
        lo.location = (0, -0.3, 2.2)
    if which == "all":
        shots.pop("propsL"); shots.pop("propsR")
    todo = list(shots) if which == "all" else [which]
    for name in todo:
        if name == "back":
            ph.rotation_euler = (0, math.radians(180), math.radians(20))
            ph.location = (0.03, -0.12, 0.74 + 0.0039 + 0.0001)
            cam = camera("cam_back", (0.12, -0.34, 0.90), (0.03, -0.10, 0.745), lens=70, fstop=4.0)
        else:
            cam = camera("cam_" + name, **shots[name])
        sc.camera = cam
        sc.render.filepath = os.path.join(OUT, "env_%s.png" % name)
        bpy.ops.render.render(write_still=True)
        print("saved", sc.render.filepath)


if __name__ == "__main__":
    main()
