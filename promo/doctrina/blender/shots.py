"""Кадри ролика Doctrina.
    <bpy-python> -I shots.py <кадр|all> [масштаб=0.5] [семпли=64]
Результат: ../out/shot_<кадр>.png
"""
import math, os, sys

HERE = "/home/user/Lec/promo/doctrina/blender"
sys.path.insert(0, HERE)
import bpy
from mathutils import Vector, Matrix

import env as envmod
import phone as phonemod
import hero as heromod
import rigtools as rt

USE_CLOTH = os.environ.get("DOCTRINA_CLOTH", "1") == "1"

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "out")
UI = os.path.join(ROOT, "ui", "png")

SHOTS = {
    # 1. Загальний план: ніч, стіл, лампа, місто за вікном, герой спиною до нас
    "wide": dict(cam=(-1.20, -1.62, 1.40), look=(0.10, -0.05, 1.00), lens=30, fstop=1.4,
                 focus="phone", screen="03-question.png", glow=1.4,
                 glow_color=(0.80, 0.86, 1.0), lamp=75.0, lamp_cone=108, fill=16.0, rim=150.0),
    # 2. Через плече: екран із питанням у різкості
    "ots": dict(cam=(0.30, -0.66, 1.275), look=(0.035, -0.03, 0.945), lens=70, fstop=2.2,
                focus="phone", screen="03-question.png", glow=0.9,
                glow_color=(0.80, 0.86, 1.0)),
    # 3. Макро: великий палець над правильною відповіддю
    "macro": dict(cam_phone=(-0.105, -0.120, 0.165), look_phone=(0.002, 0.004, 0.002),
                  lens=85, fstop=3.2, focus="look", screen="04-question-selected.png",
                  glow=1.1, glow_color=(1.0, 0.86, 0.62), lamp=40.0),
    # 4. Спереду: обличчя у світлі екрана
    "front": dict(cam=(-0.30, 0.80, 0.90), look=(0.02, -0.12, 1.06), lens=58, fstop=1.6,
                  focus="phone", screen="05-question-correct.png", glow=1.6,
                  glow_color=(0.70, 1.0, 0.85), lamp=7.0, exposure=-1.5, rim=170.0, fill=10.0),
}


def setup_render(scale, samples, exposure=-1.25):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 6
    sc.cycles.diffuse_bounces = 3
    sc.cycles.glossy_bounces = 4
    sc.cycles.transparent_max_bounces = 12
    sc.cycles_curves.subdivisions = 3
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.cycles.sample_clamp_indirect = 8.0
    sc.render.resolution_x = int(1920 * scale)
    sc.render.resolution_y = int(1080 * scale)
    sc.render.resolution_percentage = 100
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 4
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = exposure
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "16"
    return sc


def area(name, loc, target, power, color, size=0.6, size_y=None, spread=None):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = power
    ld.color = color
    ld.size = size
    if size_y:
        ld.shape = "RECTANGLE"
        ld.size_y = size_y
    if spread:
        ld.spread = math.radians(spread)
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    rt.look_at(ob, loc, target)
    ob.visible_camera = False
    return ob


def build(screen="03-question.png", quality=1.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if bpy.context.scene.world is None:
        bpy.context.scene.world = bpy.data.worlds.new("World")
    env = envmod.build_env()
    ph = phonemod.build_phone(os.path.join(UI, screen), screen_strength=3.2)
    H = heromod.build(phone_obj=ph, subsurf=2, quality=quality, hair=False,
                      garments=not USE_CLOTH)
    if USE_CLOTH:
        import cloth as clothmod
        H.update(clothmod.dress(H, quality=quality))
    import groom as groommod
    H["groom"] = groommod.add_groom(H, quality=quality)
    glow = phonemod.add_screen_glow(ph, power=0.9)
    # лампа світить на стіл, а не в обличчя: вужчий конус із м'яким краєм
    ll = env["lamp_light"].data
    ll.spot_size = math.radians(84)
    ll.spot_blend = 0.6
    # контрове холодне світло від вікна: окреслює плечі й волосся
    rim = area("RimWindow", (0.75, 1.15, 1.75), (0.0, -0.40, 1.15), 90.0,
               (0.45, 0.62, 1.0), size=1.1, size_y=1.3)
    # ледь помітне заповнення кімнати позаду героя
    fill = area("RoomFill", (-1.4, -1.7, 2.2), (0.0, -0.4, 0.9), 30.0,
                (0.55, 0.65, 1.0), size=2.0)
    return dict(env=env, phone=ph, hero=H, glow=glow, rim=rim, fill=fill)


def make_camera(S, spec):
    cd = bpy.data.cameras.new("Cam")
    cd.lens = spec["lens"]
    cd.sensor_width = 36
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = spec["fstop"]
    cd.dof.aperture_blades = 0
    cd.clip_start = 0.01
    cd.clip_end = 2000
    ob = bpy.data.objects.new("Cam", cd)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    if "cam_phone" in spec:
        Mp = S["phone"].matrix_world
        spec = dict(spec, cam=tuple(Mp @ Vector(spec["cam_phone"])),
                    look=tuple(Mp @ Vector(spec["look_phone"])))
    rt.look_at(ob, spec["cam"], spec["look"])
    bpy.context.view_layer.update()
    H = S["hero"]
    rig = H["rig"]
    f = spec.get("focus", "phone")
    if f == "phone":
        p = S["phone"].matrix_world.translation
    elif f == "thumb":
        p = rig.matrix_world @ rig.pose.bones["finger1-3.R"].tail
    elif f == "face":
        p = rig.matrix_world @ rig.pose.bones["head"].matrix @ (
            rig.data.bones["head"].matrix_local.inverted()
            @ ((H["joints"]["l-eye"] + H["joints"]["r-eye"]) / 2))
    elif f == "look":
        p = Vector(spec["look"])
    else:
        p = Vector(f)
    fwd = (Vector(spec["look"]) - Vector(spec["cam"])).normalized()
    cd.dof.focus_distance = (Vector(p) - Vector(spec["cam"])).dot(fwd)
    return ob


def render(S, name, spec, sc):
    phonemod.set_screen(S["phone"], os.path.join(UI, spec["screen"]))
    S["glow"].data.energy = spec.get("glow", 0.9)
    S["glow"].data.color = spec.get("glow_color", (0.8, 0.86, 1.0))
    S["env"]["lamp_light"].data.energy = spec.get("lamp", 50.0)
    S["env"]["lamp_light"].data.spot_size = math.radians(spec.get("lamp_cone", 84))
    S["rim"].data.energy = spec.get("rim", 90.0)
    S["fill"].data.energy = spec.get("fill", 30.0)
    sc.view_settings.exposure = spec.get("exposure", -1.25)
    cam = make_camera(S, spec)
    sc.camera = cam
    sc.render.filepath = os.path.join(OUT, "shot_%s.png" % name)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    which = args[0] if args else "all"
    scale = float(args[1]) if len(args) > 1 else 0.5
    samples = int(args[2]) if len(args) > 2 else 64
    S = build(quality=1.0 if scale >= 0.75 else 0.6)
    sc = setup_render(scale, samples)
    for name in (list(SHOTS) if which == "all" else which.split(",")):
        render(S, name, SHOTS[name], sc)
        print("saved shot", name)


if __name__ == "__main__":
    main()
