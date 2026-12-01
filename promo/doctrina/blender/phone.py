"""Смартфон для ролика Doctrina: узагальнена сучасна модель без логотипів.

API:
    build_phone(screen_image_path, name="Phone", screen_strength=3.0) -> Object
    set_screen(phone, path, frame_start=1)          # зображення / тека з кадрами / відеофайл
    set_screen_strength(phone, value)
    add_screen_glow(phone, power=0.4, color=(...))  # допоміжне світло «від екрана» (Area)

Об'єкт один (усі частини злиті), початок координат — центр корпусу,
екран дивиться в +Z, верх телефона — у +Y. Розміри 71.5 × 146.7 × 7.8 мм
(+ виступ блока камер ззаду ≈ 2 мм).
"""
import math
import os

import bmesh
import bpy

from butil import (add_box, add_cylinder, add_prism, circle_pts, finish_mesh, get_principled,
                   new_mat, new_obj, principled, rounded_rect, weighted_normals)

MM = 0.001
W, H, T = 71.5 * MM, 146.7 * MM, 7.8 * MM
R_CORNER = 11.0 * MM
GLASS_INSET = 0.9 * MM
# Видима область екрана: співвідношення точно 1170:2532
SCREEN_INSET_Y = 2.7 * MM
SCREEN_H = H - 2 * SCREEN_INSET_Y
SCREEN_W = SCREEN_H * 1170.0 / 2532.0
SCREEN_INSET_X = (W - SCREEN_W) / 2
SCREEN_R = 8.4 * MM
SCREEN_Z = T / 2 + 0.02 * MM

SCREEN_MAT = "PhoneScreen"


# ----------------------------------------------------------------------------
# Матеріали
# ----------------------------------------------------------------------------

def _mat_frame():
    mat = principled("PhoneFrame", color=(0.46, 0.45, 0.43), rough=0.34, metallic=1.0)
    # ледь помітна матова зернистість титану
    nt = mat.node_tree
    p = get_principled(mat)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 6000.0
    nz.inputs["Detail"].default_value = 2.0
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.06
    bp.inputs["Distance"].default_value = 0.00002
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    return mat


def _mat_front_glass():
    return principled("PhoneGlassFront", color=(0.004, 0.004, 0.005), rough=0.035,
                      Coat_Weight=1.0, Coat_Roughness=0.02, IOR=1.52)


def _mat_back_glass():
    mat = principled("PhoneGlassBack", color=(0.028, 0.03, 0.034), rough=0.42,
                     Coat_Weight=0.25, Coat_Roughness=0.3, IOR=1.5)
    return mat


def _mat_lens():
    return principled("PhoneLens", color=(0.002, 0.002, 0.004), rough=0.02,
                      Coat_Weight=1.0, Coat_Roughness=0.0, IOR=1.7)


def _mat_dark():
    return principled("PhoneDark", color=(0.006, 0.006, 0.007), rough=0.5)


def _mat_screen(name, screen_strength):
    mat, nodes, links, out = new_mat(name)
    p = nodes.new("ShaderNodeBsdfPrincipled")
    p.name = "Principled"
    p.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    p.inputs["Roughness"].default_value = 0.045
    p.inputs["IOR"].default_value = 1.52
    p.inputs["Coat Weight"].default_value = 1.0
    p.inputs["Coat Roughness"].default_value = 0.02

    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "ScreenUV"
    tex = nodes.new("ShaderNodeTexImage")
    tex.name = "ScreenImage"
    tex.extension = "CLIP"
    tex.interpolation = "Cubic"
    links.new(uv.outputs["UV"], tex.inputs["Vector"])

    strength = nodes.new("ShaderNodeValue")
    strength.name = "ScreenStrength"
    strength.label = "ScreenStrength"
    strength.outputs[0].default_value = screen_strength

    # легке падіння яскравості під гострим кутом, як у справжнього OLED під склом
    lw = nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.25
    inv = nodes.new("ShaderNodeMapRange")
    inv.inputs["From Min"].default_value = 0.0
    inv.inputs["From Max"].default_value = 1.0
    inv.inputs["To Min"].default_value = 1.0
    inv.inputs["To Max"].default_value = 0.55
    links.new(lw.outputs["Facing"], inv.inputs["Value"])
    mul = nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    links.new(strength.outputs[0], mul.inputs[0])
    links.new(inv.outputs["Result"], mul.inputs[1])

    links.new(tex.outputs["Color"], p.inputs["Emission Color"])
    links.new(mul.outputs[0], p.inputs["Emission Strength"])
    links.new(p.outputs["BSDF"], out.inputs["Surface"])
    return mat


# ----------------------------------------------------------------------------
# Геометрія
# ----------------------------------------------------------------------------

def build_phone(screen_image_path, name="Phone", screen_strength=3.0):
    mats = [_mat_frame(), _mat_front_glass(), _mat_screen(SCREEN_MAT, screen_strength),
            _mat_back_glass(), _mat_lens(), _mat_dark()]
    FRAME, GLASS, SCREEN, BACK, LENS, DARK = range(6)

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("ScreenUV")

    # Корпус-рамка
    body_h = T - 0.6 * MM  # скло виступає на 0.3 мм з кожного боку
    add_prism(bm, rounded_rect(W, H, R_CORNER, seg=14), -body_h / 2, body_h / 2, FRAME,
              bevel_top=1.25 * MM, bevel_bottom=1.25 * MM, seg=4)

    # Переднє скло (чорна рамка довкола екрана)
    gw, gh, gr = W - 2 * GLASS_INSET, H - 2 * GLASS_INSET, R_CORNER - GLASS_INSET
    add_prism(bm, rounded_rect(gw, gh, gr, seg=14), T / 2 - 0.7 * MM, T / 2, GLASS,
              bevel_top=0.3 * MM, seg=3, cap_bottom=False)
    # Заднє скло
    add_prism(bm, rounded_rect(gw, gh, gr, seg=14), -T / 2, -T / 2 + 0.7 * MM, BACK,
              bevel_bottom=0.3 * MM, seg=3, cap_top=False)

    # Екран: площина з UV рівно по видимій області
    pts = rounded_rect(SCREEN_W, SCREEN_H, SCREEN_R, seg=12)
    sv = [bm.verts.new((x, y, SCREEN_Z)) for x, y in pts]
    sf = bm.faces.new(sv)
    sf.material_index = SCREEN
    for loop in sf.loops:
        x, y = loop.vert.co.x, loop.vert.co.y
        loop[uv_layer].uv = ((x + SCREEN_W / 2) / SCREEN_W, (y + SCREEN_H / 2) / SCREEN_H)

    # Виріз-«пігулка» фронтальної камери
    pill_w, pill_h = 19.0 * MM, 5.6 * MM
    pill_cy = H / 2 - SCREEN_INSET_Y - 3.4 * MM - pill_h / 2
    pv = [bm.verts.new((x, y, SCREEN_Z + 0.02 * MM)) for x, y in
          rounded_rect(pill_w, pill_h, pill_h / 2 - 1e-5, seg=10, cy=pill_cy)]
    pf = bm.faces.new(pv)
    pf.material_index = GLASS
    # лінза в пігулці
    lv = [bm.verts.new((x, y, SCREEN_Z + 0.03 * MM)) for x, y in
          circle_pts(1.5 * MM, 20, cx=pill_w / 2 - pill_h / 2, cy=pill_cy)]
    lf = bm.faces.new(lv)
    lf.material_index = LENS

    # Блок камер ззаду (якщо дивитися ззаду — зліва вгорі, тобто на боці +X)
    cam_cx, cam_cy = W / 2 - 4.5 * MM - 17.5 * MM, H / 2 - 4.5 * MM - 17.5 * MM
    zb = -T / 2
    add_prism(bm, rounded_rect(35 * MM, 35 * MM, 9.5 * MM, seg=10, cx=cam_cx, cy=cam_cy),
              zb - 1.0 * MM, zb + 0.2 * MM, BACK, bevel_bottom=0.5 * MM, seg=3, cap_top=False)
    lenses = [(cam_cx + 8.3 * MM, cam_cy + 8.3 * MM), (cam_cx + 8.3 * MM, cam_cy - 8.3 * MM),
              (cam_cx - 8.3 * MM, cam_cy)]
    for lx, ly in lenses:
        # металеве кільце
        add_cylinder(bm, 7.0 * MM, zb - 2.0 * MM, zb - 0.9 * MM, seg=40, center=(lx, ly),
                     bevel_bottom=0.35 * MM, mat_index=FRAME)
        # темна вставка
        add_cylinder(bm, 5.9 * MM, zb - 2.03 * MM, zb - 1.0 * MM, seg=40, center=(lx, ly), mat_index=DARK)
        # скло лінзи
        add_cylinder(bm, 3.6 * MM, zb - 2.06 * MM, zb - 1.0 * MM, seg=32, center=(lx, ly), mat_index=LENS)
    # спалах і мікрофон
    add_cylinder(bm, 2.3 * MM, zb - 1.12 * MM, zb - 0.9 * MM, seg=24,
                 center=(cam_cx - 8.3 * MM, cam_cy + 10.5 * MM), mat_index=GLASS)
    add_cylinder(bm, 0.6 * MM, zb - 1.06 * MM, zb - 0.9 * MM, seg=12,
                 center=(cam_cx - 8.3 * MM, cam_cy - 10.5 * MM), mat_index=DARK)

    # Кнопки: живлення справа, гучність і дія зліва
    bx = W / 2 + 0.15 * MM
    add_box(bm, (1.3 * MM, 19 * MM, 2.6 * MM), center=(bx, 14 * MM, 0), bevel=0.45 * MM, seg=2, mat_index=FRAME)
    add_box(bm, (1.3 * MM, 11.5 * MM, 2.6 * MM), center=(-bx, 26 * MM, 0), bevel=0.45 * MM, seg=2, mat_index=FRAME)
    add_box(bm, (1.3 * MM, 11.5 * MM, 2.6 * MM), center=(-bx, 11 * MM, 0), bevel=0.45 * MM, seg=2, mat_index=FRAME)
    add_box(bm, (1.3 * MM, 6.0 * MM, 2.6 * MM), center=(-bx, 43 * MM, 0), bevel=0.45 * MM, seg=2, mat_index=FRAME)

    # Роз'єм і отвори динаміка знизу
    by = -H / 2 - 0.01 * MM
    add_box(bm, (8.6 * MM, 0.3 * MM, 2.7 * MM), center=(0, by + 0.1 * MM, 0), bevel=0.1 * MM, seg=1, mat_index=DARK)
    for i in range(5):
        for sgn in (-1, 1):
            add_box(bm, (1.1 * MM, 0.3 * MM, 1.1 * MM), center=(sgn * (10 * MM + i * 2.4 * MM), by + 0.1 * MM, 0),
                    bevel=0.3 * MM, seg=1, mat_index=DARK)

    me = finish_mesh(bm, name, smooth=True, sharp_angle=50.0)
    obj = new_obj(name, me, mats)
    weighted_normals(obj)
    obj["doctrina_phone"] = True
    if screen_image_path:
        set_screen(obj, screen_image_path)
    return obj


# ----------------------------------------------------------------------------
# Керування екраном
# ----------------------------------------------------------------------------

def _screen_material(phone):
    for m in phone.data.materials:
        if m and m.name.startswith(SCREEN_MAT):
            return m
    raise RuntimeError("PhoneScreen material not found")


def set_screen(phone, path, frame_start=1):
    """Замінює вміст екрана.
    path — файл зображення, тека з кадрами (0001.png …) або відеофайл.
    Для послідовності кадр 1 показується на кадрі сцени frame_start."""
    mat = _screen_material(phone)
    tex = mat.node_tree.nodes["ScreenImage"]
    path = os.path.abspath(path)
    if os.path.isdir(path):
        files = sorted(f for f in os.listdir(path) if f.lower().endswith((".png", ".jpg", ".jpeg")))
        if not files:
            raise RuntimeError("no frames in " + path)
        img = bpy.data.images.load(os.path.join(path, files[0]), check_existing=True)
        img.source = "SEQUENCE"
        tex.image = img
        tex.image_user.frame_duration = len(files)
        tex.image_user.frame_start = frame_start
        tex.image_user.frame_offset = 0
        tex.image_user.use_auto_refresh = True
        tex.image_user.use_cyclic = False
    elif path.lower().endswith((".mp4", ".mov", ".mkv", ".webm")):
        img = bpy.data.images.load(path, check_existing=True)
        img.source = "MOVIE"
        tex.image = img
        tex.image_user.frame_duration = max(1, img.frame_duration)
        tex.image_user.frame_start = frame_start
        tex.image_user.use_auto_refresh = True
    else:
        img = bpy.data.images.load(path, check_existing=True)
        tex.image = img
    try:
        img.colorspace_settings.name = "sRGB"
    except Exception:
        pass
    return img


def set_screen_strength(phone, value):
    mat = _screen_material(phone)
    mat.node_tree.nodes["ScreenStrength"].outputs[0].default_value = value


def add_screen_glow(phone, power=0.4, color=(0.75, 0.85, 1.0), name=None):
    """Допоміжне джерело над екраном: імітує світло екрана на руках і обличчі,
    коли інтерфейс темний. Не видно в камері та у відбиттях."""
    ld = bpy.data.lights.new((name or phone.name + "_Glow"), "AREA")
    ld.shape = "RECTANGLE"
    ld.size = SCREEN_W * 0.9
    ld.size_y = SCREEN_H * 0.9
    ld.energy = power
    ld.color = color
    try:
        ld.spread = math.radians(150)
    except Exception:
        pass
    lo = bpy.data.objects.new(ld.name, ld)
    for col in phone.users_collection:
        col.objects.link(lo)
    if not phone.users_collection:
        bpy.context.scene.collection.objects.link(lo)
    lo.parent = phone
    lo.location = (0, 0, SCREEN_Z + 0.5 * MM)
    lo.rotation_euler = (math.pi, 0, 0)  # Area світить у −Z, розвертаємо в +Z
    lo.visible_camera = False
    lo.visible_glossy = False
    return lo
