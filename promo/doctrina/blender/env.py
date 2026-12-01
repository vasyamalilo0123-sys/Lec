"""Процедурне оточення для ролика Doctrina: нічна кімната, стіл, лампа, місто за вікном.

API:
    build_env(collection=None) -> dict
    set_city_strength(env, value)
    set_lamp(env, power=None, bulb=None)

Координати: метри, Z угору. Стільниця z=0.74, центр (0,0), 1.5 × 0.7.
Герой сидить з боку −Y обличчям до +Y. Стіна з вікном — y=+1.3.
Вільна зона для рук із телефоном: x∈[−0.25,0.25], y∈[−0.3,0.05].
"""
import math
import os
import random

import bmesh
import bpy
from mathutils import Vector

import butil
from butil import (add_box, add_cylinder, add_prism, box_obj, cyl_obj, empty, finish_mesh,
                   get_principled, lathe, new_mat, new_obj, principled, ramp, rounded_rect,
                   tube_between, weighted_normals, wood_material, add_noise_bump)

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.normpath(os.path.join(HERE, "..", "tex"))
FONT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "kit", "fonts", "FixelDisplay-SemiBold.ttf"))

DESK_Z = 0.74
ROOM_X = (-1.8, 1.8)
ROOM_Y = (-2.1, 1.3)
ROOM_H = 2.7
WIN_X = (-0.40, 1.10)
WIN_Z = (0.90, 2.30)
WALL_T = 0.22

WARM = (1.0, 0.66, 0.36)   # ≈2900K


# ----------------------------------------------------------------------------
# Матеріали
# ----------------------------------------------------------------------------

def _mat_wall():
    mat = principled("WallPaint", color=(0.043, 0.056, 0.060), rough=0.88)
    nt = mat.node_tree
    p = get_principled(mat)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    # великі плями нерівномірності фарби
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 1.3
    n1.inputs["Detail"].default_value = 5.0
    cr = ramp(nt.nodes, [(0.3, (0.036, 0.047, 0.051)), (0.7, (0.050, 0.064, 0.068))])
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
    nt.links.new(n1.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], p.inputs["Base Color"])
    # «апельсинова кірка» від валика
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 260.0
    n2.inputs["Detail"].default_value = 2.0
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.12
    bp.inputs["Distance"].default_value = 0.0005
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])
    nt.links.new(n2.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    return mat


def _mat_black_metal(name="BlackMetal"):
    mat = principled(name, color=(0.012, 0.012, 0.013), rough=0.42, Specular_IOR_Level=0.5)
    add_noise_bump(mat, scale=2500.0, strength=0.04, distance=0.0001)
    return mat


def _mat_fabric(name, color, rough=0.9, bump=0.25, scale=900.0):
    mat = principled(name, color=color, rough=rough, Sheen_Weight=0.35, Sheen_Roughness=0.5)
    add_noise_bump(mat, scale=scale, strength=bump, distance=0.0004, detail=1.0)
    return mat


def _mat_curtain():
    mat, nodes, links, out = new_mat("Curtain")
    p = nodes.new("ShaderNodeBsdfPrincipled")
    p.name = "Principled"
    p.inputs["Base Color"].default_value = (0.36, 0.34, 0.30, 1)
    p.inputs["Roughness"].default_value = 0.92
    p.inputs["Sheen Weight"].default_value = 0.3
    tr = nodes.new("ShaderNodeBsdfTranslucent")
    tr.inputs["Color"].default_value = (0.42, 0.40, 0.36, 1)
    mix = nodes.new("ShaderNodeMixShader")
    mix.inputs["Fac"].default_value = 0.22
    # переплетення ниток
    tc = nodes.new("ShaderNodeTexCoord")
    mp = nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 0.12)
    nz = nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 700.0
    nz.inputs["Detail"].default_value = 1.0
    bp = nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.3
    bp.inputs["Distance"].default_value = 0.0004
    links.new(tc.outputs["Object"], mp.inputs["Vector"])
    links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    links.new(nz.outputs["Fac"], bp.inputs["Height"])
    links.new(bp.outputs["Normal"], p.inputs["Normal"])
    links.new(bp.outputs["Normal"], tr.inputs["Normal"])
    links.new(p.outputs["BSDF"], mix.inputs[1])
    links.new(tr.outputs["BSDF"], mix.inputs[2])
    links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def _mat_window_glass():
    mat, nodes, links, out = new_mat("WindowGlass")
    tr = nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (0.93, 0.96, 0.97, 1)
    gl = nodes.new("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = 0.0
    fr = nodes.new("ShaderNodeFresnel")
    fr.inputs["IOR"].default_value = 1.5
    mix = nodes.new("ShaderNodeMixShader")
    links.new(fr.outputs["Fac"], mix.inputs["Fac"])
    links.new(tr.outputs["BSDF"], mix.inputs[1])
    links.new(gl.outputs["BSDF"], mix.inputs[2])
    links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def _mat_city_lights(strength=14.0):
    mat, nodes, links, out = new_mat("CityLights")
    at = nodes.new("ShaderNodeAttribute")
    at.attribute_name = "Col"
    em = nodes.new("ShaderNodeEmission")
    val = nodes.new("ShaderNodeValue")
    val.name = "CityStrength"
    val.label = "CityStrength"
    val.outputs[0].default_value = strength
    links.new(at.outputs["Color"], em.inputs["Color"])
    links.new(val.outputs[0], em.inputs["Strength"])
    links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def _mat_pages():
    mat, nodes, links, out = new_mat("BookPages")
    p = nodes.new("ShaderNodeBsdfPrincipled")
    p.name = "Principled"
    p.inputs["Roughness"].default_value = 0.85
    tc = nodes.new("ShaderNodeTexCoord")
    wv = nodes.new("ShaderNodeTexWave")
    wv.wave_type = "BANDS"
    wv.bands_direction = "Z"
    wv.inputs["Scale"].default_value = 130.0
    wv.inputs["Distortion"].default_value = 1.2
    wv.inputs["Detail"].default_value = 2.0
    cr = ramp(nodes, [(0.2, (0.52, 0.47, 0.37)), (0.8, (0.78, 0.73, 0.62))])
    bp = nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.5
    bp.inputs["Distance"].default_value = 0.0003
    links.new(tc.outputs["Object"], wv.inputs["Vector"])
    links.new(wv.outputs["Fac"], cr.inputs["Fac"])
    links.new(cr.outputs["Color"], p.inputs["Base Color"])
    links.new(wv.outputs["Fac"], bp.inputs["Height"])
    links.new(bp.outputs["Normal"], p.inputs["Normal"])
    links.new(p.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _mat_cover(name, color):
    mat = principled(name, color=color, rough=0.55, Coat_Weight=0.08, Coat_Roughness=0.4)
    add_noise_bump(mat, scale=1800.0, strength=0.18, distance=0.0002, detail=2.0)
    return mat


def _mat_ceramic():
    mat = principled("Ceramic", color=(0.62, 0.59, 0.53), rough=0.28, Coat_Weight=0.6, Coat_Roughness=0.12)
    nt = mat.node_tree
    p = get_principled(mat)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vo = nt.nodes.new("ShaderNodeTexNoise")
    vo.inputs["Scale"].default_value = 420.0
    vo.inputs["Detail"].default_value = 0.0
    cr = ramp(nt.nodes, [(0.70, (0.62, 0.59, 0.53)), (0.76, (0.18, 0.13, 0.09))], interp="EASE")
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    nt.links.new(vo.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], p.inputs["Base Color"])
    return mat


def _mat_notebook_paper():
    mat, nodes, links, out = new_mat("NotebookPaper")
    p = nodes.new("ShaderNodeBsdfPrincipled")
    p.name = "Principled"
    p.inputs["Roughness"].default_value = 0.8
    path = os.path.join(TEX, "notebook_spread.png")
    if os.path.exists(path):
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(path, check_existing=True)
        tex.extension = "EXTEND"
        links.new(tex.outputs["Color"], p.inputs["Base Color"])
    else:
        p.inputs["Base Color"].default_value = (0.8, 0.77, 0.68, 1)
    links.new(p.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _mat_aluminium():
    mat = principled("Aluminium", color=(0.50, 0.51, 0.53), rough=0.36, metallic=1.0)
    add_noise_bump(mat, scale=5000.0, strength=0.05, distance=0.00003, detail=1.0)
    return mat


def _mat_emission(name, color, strength):
    mat, nodes, links, out = new_mat(name)
    em = nodes.new("ShaderNodeEmission")
    em.name = "Emission"
    em.inputs["Color"].default_value = (*color, 1)
    em.inputs["Strength"].default_value = strength
    links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def _setup_world():
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("NightSky")
        bpy.context.scene.world = world
    world.name = "NightSky"
    try:
        world.use_nodes = True
    except Exception:
        pass
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.name = "Background"
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    # заграва міста над обрієм → темно-синє небо
    cr = ramp(nt.nodes, [(0.42, (0.030, 0.022, 0.020)), (0.52, (0.022, 0.024, 0.040)),
                         (0.72, (0.006, 0.009, 0.022)), (1.0, (0.002, 0.003, 0.010))])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -1.0
    mr.inputs["From Max"].default_value = 1.0
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return world


# ----------------------------------------------------------------------------
# Кімната
# ----------------------------------------------------------------------------

def _build_room(env):
    wall = _mat_wall()
    ceiling_mat = principled("CeilingPaint", color=(0.22, 0.22, 0.21), rough=0.9)
    floor_mat = wood_material("FloorWood", dark=(0.035, 0.02, 0.011), mid=(0.085, 0.048, 0.025),
                              light=(0.14, 0.085, 0.045), grain_axis="X", scale=1.0, rough=0.38,
                              coat=0.3, planks=(1.25, 0.14), bump=0.2)
    x0, x1 = ROOM_X
    y0, y1 = ROOM_Y
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    sx, sy = x1 - x0, y1 - y0
    walls = []
    floor = box_obj("Floor", (sx + 0.6, sy + 0.6, 0.1), loc=(cx, cy, -0.05), bevel=0, mat=floor_mat)
    ceiling = box_obj("Ceiling", (sx + 0.6, sy + 0.6, 0.1), loc=(cx, cy, ROOM_H + 0.05), bevel=0, mat=ceiling_mat)
    walls.append(box_obj("WallBack", (sx + 0.6, WALL_T, ROOM_H), loc=(cx, y0 - WALL_T / 2, ROOM_H / 2), bevel=0, mat=wall))
    walls.append(box_obj("WallLeft", (WALL_T, sy, ROOM_H), loc=(x0 - WALL_T / 2, cy, ROOM_H / 2), bevel=0, mat=wall))
    walls.append(box_obj("WallRight", (WALL_T, sy, ROOM_H), loc=(x1 + WALL_T / 2, cy, ROOM_H / 2), bevel=0, mat=wall))
    # стіна з вікном: чотири частини довкола прорізу
    wy = y1 + WALL_T / 2
    wx0, wx1 = WIN_X
    wz0, wz1 = WIN_Z
    ex0, ex1 = x0 - 0.3, x1 + 0.3
    walls.append(box_obj("WallWinL", (wx0 - ex0, WALL_T, ROOM_H), loc=((wx0 + ex0) / 2, wy, ROOM_H / 2), bevel=0.003, mat=wall))
    walls.append(box_obj("WallWinR", (ex1 - wx1, WALL_T, ROOM_H), loc=((wx1 + ex1) / 2, wy, ROOM_H / 2), bevel=0.003, mat=wall))
    walls.append(box_obj("WallWinBottom", (wx1 - wx0, WALL_T, wz0), loc=((wx0 + wx1) / 2, wy, wz0 / 2), bevel=0.003, mat=wall))
    walls.append(box_obj("WallWinTop", (wx1 - wx0, WALL_T, ROOM_H - wz1), loc=((wx0 + wx1) / 2, wy, (ROOM_H + wz1) / 2), bevel=0.003, mat=wall))

    # плінтуси
    base_mat = principled("Baseboard", color=(0.03, 0.038, 0.041), rough=0.5)
    box_obj("BaseboardWin", (sx, 0.014, 0.08), loc=(cx, y1 - 0.007, 0.04), bevel=0.003, mat=base_mat)
    box_obj("BaseboardBack", (sx, 0.014, 0.08), loc=(cx, y0 + 0.007, 0.04), bevel=0.003, mat=base_mat)
    box_obj("BaseboardL", (0.014, sy, 0.08), loc=(x0 + 0.007, cy, 0.04), bevel=0.003, mat=base_mat)
    box_obj("BaseboardR", (0.014, sy, 0.08), loc=(x1 - 0.007, cy, 0.04), bevel=0.003, mat=base_mat)

    env.update(floor=floor, ceiling=ceiling, walls=walls)


def _build_window(env):
    wx0, wx1 = WIN_X
    wz0, wz1 = WIN_Z
    wcx = (wx0 + wx1) / 2
    wcz = (wz0 + wz1) / 2
    ww, wh = wx1 - wx0, wz1 - wz0
    y1 = ROOM_Y[1]
    fy = y1 + 0.13          # площина рами в глибині прорізу
    frame_mat = principled("WindowFrame", color=(0.02, 0.022, 0.024), rough=0.4)
    sill_mat = principled("WindowSill", color=(0.42, 0.41, 0.39), rough=0.35, Coat_Weight=0.2)
    root = empty("Window", loc=(wcx, fy, wcz))
    bar, depth = 0.055, 0.07
    box_obj("WinFrameL", (bar, depth, wh), loc=(-ww / 2 + bar / 2, 0, 0), bevel=0.004, mat=frame_mat, parent=root)
    box_obj("WinFrameR", (bar, depth, wh), loc=(ww / 2 - bar / 2, 0, 0), bevel=0.004, mat=frame_mat, parent=root)
    box_obj("WinFrameT", (ww, depth, bar), loc=(0, 0, wh / 2 - bar / 2), bevel=0.004, mat=frame_mat, parent=root)
    box_obj("WinFrameB", (ww, depth, bar), loc=(0, 0, -wh / 2 + bar / 2), bevel=0.004, mat=frame_mat, parent=root)
    box_obj("WinMullion", (0.06, depth, wh), loc=(-ww * 0.12, 0, 0), bevel=0.004, mat=frame_mat, parent=root)
    # ручка
    box_obj("WinHandle", (0.022, 0.03, 0.12), loc=(-ww * 0.12, -depth / 2 - 0.02, -0.05), bevel=0.006, seg=3,
            mat=principled("HandleSteel", color=(0.55, 0.55, 0.56), rough=0.3, metallic=1.0), parent=root)
    # скло: одна площина
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((-ww / 2, 0, -wh / 2), (ww / 2, 0, -wh / 2), (ww / 2, 0, wh / 2), (-ww / 2, 0, wh / 2))]
    bm.faces.new(vs)
    glass = new_obj("WindowGlass", finish_mesh(bm, "WindowGlass", smooth=False), _mat_window_glass(), parent=root)
    glass.visible_shadow = False
    # підвіконня
    sill = box_obj("WindowSill", (ww + 0.12, WALL_T + 0.07, 0.03),
                   loc=(wcx, y1 + WALL_T / 2 - 0.035, wz0 + 0.015), bevel=0.006, seg=3, mat=sill_mat)

    # холодне світло з вікна (місячне/заграва міста)
    ld = bpy.data.lights.new("WindowLight", "AREA")
    ld.shape = "RECTANGLE"
    ld.size = ww * 0.95
    ld.size_y = wh * 0.95
    ld.energy = 45.0
    ld.color = (0.50, 0.66, 1.0)
    wl = bpy.data.objects.new("WindowLight", ld)
    butil.link(wl)
    wl.location = (wcx, y1 + WALL_T + 0.25, wcz + 0.15)
    # Area світить у −Z → розвертаємо в −Y і трохи вниз, на стіл
    wl.rotation_euler = (math.radians(-78), 0, 0)
    wl.visible_glossy = False
    wl.visible_camera = False

    # штори та карниз
    cur = _mat_curtain()
    rod_mat = _mat_black_metal("RodMetal")
    cy = y1 - 0.11
    tube_between("CurtainRod", (wx0 - 0.75, cy, 2.52), (wx1 + 0.68, cy, 2.52), 0.011, mat=rod_mat, bevel=0.003)
    curtains = []
    rnd = random.Random(3)
    for name, cx0, cw in (("CurtainL", wx0 - 0.62, 0.60), ("CurtainR", wx1 + 0.02, 0.56)):
        bm = bmesh.new()
        nx, nz = 120, 36
        ztop, zbot = 2.50, 0.035
        folds = 6.5 if name == "CurtainL" else 6.0
        ph = rnd.uniform(0, 6.28)
        grid = []
        for j in range(nz + 1):
            v = j / nz
            z = ztop + (zbot - ztop) * v
            row = []
            for i in range(nx + 1):
                u = i / nx
                amp = 0.030 + 0.016 * v
                spread = 1.0 + 0.10 * v                      # донизу складки трохи розходяться
                x = cx0 + cw / 2 + (u - 0.5) * cw * spread
                a = 2 * math.pi * folds * u + ph
                y = cy + amp * math.sin(a + 0.5 * math.sin(3.1 * v + u * 4.0)) \
                    + 0.006 * math.sin(2.3 * a + 5.0 * v)
                row.append(bm.verts.new((x, y, z)))
            grid.append(row)
        for j in range(nz):
            for i in range(nx):
                bm.faces.new((grid[j][i], grid[j + 1][i], grid[j + 1][i + 1], grid[j][i + 1]))
        ob = new_obj(name, finish_mesh(bm, name, smooth=True, sharp_angle=180), cur)
        curtains.append(ob)

    env.update(window=root, window_glass=glass, window_sill=sill, window_light=wl, curtains=curtains)


def _build_city(env):
    """Нічне місто: темні силуети та емісійні віконця й ліхтарі для боке."""
    rnd = random.Random(11)
    ox, oy = (WIN_X[0] + WIN_X[1]) / 2, ROOM_Y[1]
    ground = -27.0
    bm_b = bmesh.new()
    bm_l = bmesh.new()
    col_layer = bm_l.loops.layers.float_color.new("Col")

    palette = [((1.0, 0.60, 0.28), 0.48), ((1.0, 0.76, 0.50), 0.24), ((1.0, 0.90, 0.78), 0.12),
               ((0.62, 0.78, 1.0), 0.10), ((0.40, 0.58, 1.0), 0.02), ((1.0, 0.35, 0.45), 0.02),
               ((0.4, 1.0, 0.75), 0.02)]

    def pick():
        r = rnd.random()
        acc = 0
        for c, w in palette:
            acc += w
            if r <= acc:
                return c
        return palette[0][0]

    def quad(cx, cy, cz, w, h, color, k):
        vs = [bm_l.verts.new((cx - w / 2, cy, cz - h / 2)), bm_l.verts.new((cx + w / 2, cy, cz - h / 2)),
              bm_l.verts.new((cx + w / 2, cy, cz + h / 2)), bm_l.verts.new((cx - w / 2, cy, cz + h / 2))]
        f = bm_l.faces.new(vs)
        for lp in f.loops:
            lp[col_layer] = (color[0] * k, color[1] * k, color[2] * k, 1.0)

    def building(d, a, top, w, dp, lit):
        bx = ox + d * math.sin(a)
        by = oy + d * math.cos(a)
        h = top - ground
        add_box(bm_b, (w, dp, h), center=(bx, by, ground + h / 2))
        step_x, step_z = rnd.uniform(2.4, 3.4), rnd.uniform(2.9, 3.3)
        nxw = max(1, int((w - 1.5) / step_x))
        nzw = max(1, int((h - 2) / step_z))
        fy = by - dp / 2 - 0.2
        main_col = pick()
        for iz in range(nzw):
            cz = top - 1.8 - iz * step_z
            if cz < ground + 3:
                break
            for ix in range(nxw):
                if rnd.random() > lit:
                    continue
                cxw = bx - (nxw - 1) * step_x / 2 + ix * step_x
                color = main_col if rnd.random() < 0.55 else pick()
                quad(cxw, fy, cz, rnd.uniform(0.7, 1.5), rnd.uniform(0.9, 1.3), color, rnd.uniform(0.25, 1.2))
        if top > 55 and rnd.random() < 0.8:
            quad(bx, fy, top + 1.2, 1.1, 1.1, (1.0, 0.07, 0.04), 4.0)

    # середній план: нижчі будинки (дахи нижче рівня очей), поверх яких видно далекі
    for i in range(14):
        d = rnd.uniform(60, 140)
        a = math.radians(rnd.uniform(-50, 50))
        building(d, a, rnd.uniform(-21, -6), rnd.uniform(14, 30), rnd.uniform(10, 16),
                 rnd.choice([0.10, 0.18, 0.28, 0.4]))
    # далекий центр: щільна забудова, що росте до обрію, і вежі
    for i in range(520):
        d = rnd.uniform(160, 950)
        a = math.radians(rnd.uniform(-52, 52))
        top = -16 + rnd.uniform(0, 22) + d * rnd.uniform(0.0, 0.085)
        if rnd.random() < 0.2:
            top += rnd.uniform(20, 0.16 * d + 30)
        building(d, a, top, rnd.uniform(14, 38), rnd.uniform(10, 18), rnd.choice([0.14, 0.22, 0.32, 0.45, 0.6]))

    # вуличні ліхтарі, фари, реклама — дрібні яскраві точки нижче
    for i in range(1500):
        d = rnd.uniform(60, 900)
        a = math.radians(rnd.uniform(-50, 50))
        x = ox + d * math.sin(a)
        y = oy + d * math.cos(a)
        z = ground + rnd.uniform(4, 14)
        r = rnd.random()
        if r < 0.62:
            color, k = (1.0, 0.55, 0.20), rnd.uniform(1.5, 3.5)
        elif r < 0.8:
            color, k = (1.0, 0.92, 0.85), rnd.uniform(1.5, 3.0)
        elif r < 0.9:
            color, k = (1.0, 0.10, 0.06), rnd.uniform(1.0, 2.5)
        else:
            color, k = pick(), rnd.uniform(1.5, 3.0)
        s = rnd.uniform(0.6, 1.3)
        quad(x, y, z, s, s, color, k)

    build_mat = principled("CityBuilding", color=(0.008, 0.009, 0.012), rough=0.8)
    city = new_obj("CityBuildings", finish_mesh(bm_b, "CityBuildings", smooth=False), build_mat)
    city_mat = _mat_city_lights()
    lights = new_obj("CityLights", finish_mesh(bm_l, "CityLights", smooth=False), city_mat)
    for ob in (city, lights):
        ob.visible_shadow = False
    # далека земля, щоб унизу не світився обрій
    box_obj("CityGround", (2600, 1400, 1.0), loc=(ox, oy + 650, ground - 0.5), bevel=0, mat=build_mat)
    env.update(city=city, city_lights=lights, city_mat=city_mat)


# ----------------------------------------------------------------------------
# Меблі та реквізит
# ----------------------------------------------------------------------------

def _build_desk(env):
    top_mat = wood_material("DeskWood", dark=(0.075, 0.036, 0.016), mid=(0.20, 0.105, 0.048),
                            light=(0.31, 0.18, 0.085), grain_axis="X", scale=1.0, rough=0.36, coat=0.25, bump=0.1)
    metal = _mat_black_metal()
    root = empty("Desk", loc=(0, 0, 0))
    top = box_obj("DeskTop", (1.5, 0.7, 0.03), loc=(0, 0, DESK_Z - 0.015), bevel=0.004, seg=3, mat=top_mat, parent=root)
    weighted_normals(top)
    leg_h = DESK_Z - 0.03
    for sx in (-1, 1):
        for sy in (-1, 1):
            box_obj("DeskLeg", (0.04, 0.04, leg_h), loc=(sx * 0.70, sy * 0.30, leg_h / 2), bevel=0.004, mat=metal, parent=root)
        box_obj("DeskRailSide", (0.02, 0.56, 0.04), loc=(sx * 0.70, 0, leg_h - 0.02), bevel=0.003, mat=metal, parent=root)
    box_obj("DeskRailBack", (1.36, 0.02, 0.04), loc=(0, 0.30, leg_h - 0.02), bevel=0.003, mat=metal, parent=root)
    env.update(desk=root, desk_top=top, desk_top_z=DESK_Z)


def _build_lamp(env):
    metal = principled("LampMetal", color=(0.030, 0.027, 0.024), rough=0.38, metallic=1.0)
    add_noise_bump(metal, scale=2500.0, strength=0.04, distance=0.0001)
    inner = principled("LampInner", color=(0.62, 0.58, 0.50), rough=0.5)
    brass = principled("LampBrass", color=(0.55, 0.38, 0.16), rough=0.3, metallic=1.0)
    root = empty("Lamp", loc=(-0.58, 0.21, DESK_Z))
    cyl_obj("LampBase", 0.085, 0.016, seg=64, bevel=0.004, mat=metal, parent=root)
    stem_top = Vector((0, 0, 0.36))
    tube_between("LampStem", (0, 0, 0.014), stem_top, 0.0075, mat=metal, parent=root, seg=20)
    head_pos = Vector((0.21, -0.075, 0.44))
    target_world = Vector((0.0, -0.14, DESK_Z + 0.03))
    head_world = Vector(root.location) + head_pos
    direction = (target_world - head_world).normalized()
    # плече: від стійки до «потилиці» плафона
    back = head_pos - direction * 0.012
    tube_between("LampArm", stem_top, back, 0.0065, mat=metal, parent=root, seg=20)
    # шарніри
    for nm, p in (("LampJointA", stem_top), ("LampJointB", back)):
        bmj = bmesh.new()
        bmesh.ops.create_uvsphere(bmj, u_segments=20, v_segments=12, radius=0.013)
        new_obj(nm, finish_mesh(bmj, nm), brass, loc=p, parent=root)

    head = empty("LampHead", loc=head_pos, parent=root)
    head.rotation_mode = "QUATERNION"
    head.rotation_quaternion = Vector((0, 0, -1)).rotation_difference(direction)

    # плафон: тіло обертання, відкритий у −Z
    bm = bmesh.new()
    prof = [(0.0, 0.014), (0.016, 0.014), (0.024, 0.010), (0.029, 0.000), (0.033, -0.014),
            (0.042, -0.040), (0.058, -0.080), (0.078, -0.125), (0.0795, -0.129)]
    lathe(bm, prof, seg=64)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    shade = new_obj("LampShade", finish_mesh(bm, "LampShade", smooth=True, sharp_angle=60), [metal, inner], parent=head)
    sol = shade.modifiers.new("Solid", "SOLIDIFY")
    sol.thickness = 0.0016
    sol.offset = -1.0
    sol.material_offset = 1
    sol.material_offset_rim = 0

    # патрон і лампочка
    cyl_obj("LampSocket", 0.013, 0.03, loc=(0, 0, -0.03), seg=24, bevel=0.002, mat=brass, parent=head)
    bulb_mat = _mat_emission("LampBulb", WARM, 45.0)
    bmb = bmesh.new()
    bmesh.ops.create_uvsphere(bmb, u_segments=24, v_segments=16, radius=0.024)
    bulb = new_obj("LampBulbMesh", finish_mesh(bmb, "LampBulbMesh"), bulb_mat, loc=(0, 0, -0.052), parent=head)
    bulb.visible_shadow = False

    ld = bpy.data.lights.new("LampLight", "SPOT")
    ld.energy = 50.0
    ld.color = WARM
    ld.spot_size = math.radians(118)
    ld.spot_blend = 0.35
    ld.shadow_soft_size = 0.024
    lamp_light = bpy.data.objects.new("LampLight", ld)
    butil.link(lamp_light)
    lamp_light.parent = head
    lamp_light.location = (0, 0, -0.052)

    env.update(lamp=root, lamp_head=head, lamp_light=lamp_light, lamp_bulb=bulb, lamp_bulb_mat=bulb_mat,
               lamp_shade=shade)


def _text(name, body, size, mat, parent, loc, rot):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.extrude = 0.00015
    try:
        if os.path.exists(FONT):
            cu.font = bpy.data.fonts.load(FONT, check_existing=True)
    except Exception:
        pass
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    ob.location = loc
    ob.rotation_euler = rot
    ob.parent = parent
    butil.link(ob)
    return ob


def _build_book(name, L, W, T, cover_mat, pages_mat, foil, title, parent, loc, rz):
    root = empty(name, loc=loc, rot=(0, 0, rz), parent=parent)
    bm = bmesh.new()
    b = 0.0012
    add_box(bm, (L, W, 0.0026), center=(0, 0, 0.0013), bevel=b, mat_index=0)
    add_box(bm, (L, W, 0.0026), center=(0, 0, T - 0.0013), bevel=b, mat_index=0)
    add_box(bm, (L, 0.0034, T), center=(0, -W / 2 + 0.0017, T / 2), bevel=b, seg=3, mat_index=0)
    add_box(bm, (L - 0.008, W - 0.0075, T - 0.0052), center=(0, 0.0006, T / 2), bevel=0.0006, seg=1, mat_index=1)
    ob = new_obj(name + "_mesh", finish_mesh(bm, name), [cover_mat, pages_mat], parent=root)
    weighted_normals(ob)
    ty = -W / 2 - 0.0002
    _text(name + "_title", title, min(0.017, T * 0.42), foil, root, (0, ty, T / 2), (math.pi / 2, 0, 0))
    for sx in (-1, 1):
        box_obj(name + "_band", (0.0035, 0.0006, T * 0.86), loc=(sx * (L / 2 - 0.022), ty + 0.0002, T / 2),
                bevel=0.0002, seg=1, mat=foil, parent=root)
    return root


def _build_props(env):
    pages = _mat_pages()
    foil = principled("SpineFoil", color=(0.78, 0.63, 0.36), rough=0.32, metallic=1.0)
    cream = principled("SpineCream", color=(0.72, 0.68, 0.58), rough=0.6)

    # --- стос підручників (корінці до героя, −Y) -----------------------------
    books_root = empty("Books", loc=(0.53, 0.185, DESK_Z))
    specs = [
        ("BookAnatomy", 0.285, 0.215, 0.052, (0.16, 0.022, 0.026), "АНАТОМІЯ", foil, (0.0, 0.0), -4.0),
        ("BookTherapy", 0.270, 0.205, 0.044, (0.018, 0.035, 0.085), "ТЕРАПІЯ", cream, (0.006, -0.004), 3.5),
        ("BookPhysio", 0.262, 0.198, 0.038, (0.022, 0.065, 0.048), "ФІЗІОЛОГІЯ", foil, (-0.008, 0.003), -7.5),
        ("BookPharma", 0.240, 0.175, 0.031, (0.42, 0.37, 0.27), "ФАРМАКОЛОГІЯ",
         principled("SpineDark", color=(0.05, 0.03, 0.02), rough=0.5), (0.004, -0.006), 5.0),
    ]
    z = 0.0
    books = []
    for name, L, W, T, col, title, tmat, (dx, dy), rz in specs:
        cover = _mat_cover(name + "_cover", col)
        books.append(_build_book(name, L, W, T, cover, pages, tmat, title, books_root, (dx, dy, z), math.radians(rz)))
        z += T + 0.0004
    env.update(books=books_root, book_list=books)

    # --- розгорнутий зошит із ручкою -----------------------------------------
    nb = empty("Notebook", loc=(-0.47, -0.115, DESK_Z), rot=(0, 0, math.radians(13)))
    half, hh = 0.148, 0.105
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    nx = 48
    cols = []
    for i in range(nx + 1):
        u = i / nx
        x = -half + 2 * half * u
        t = abs(x) / half
        zt = 0.0030 + 0.0075 * (t ** 0.33) * (1 - 0.38 * t)
        top0 = bm.verts.new((x, -hh, zt))
        top1 = bm.verts.new((x, hh, zt))
        bot0 = bm.verts.new((x, -hh, 0.0024))
        bot1 = bm.verts.new((x, hh, 0.0024))
        cols.append((top0, top1, bot0, bot1, u))
    for a, b in zip(cols[:-1], cols[1:]):
        f = bm.faces.new((a[0], b[0], b[1], a[1]))
        f.material_index = 0
        for lp in f.loops:
            vx, vy = lp.vert.co.x, lp.vert.co.y
            lp[uvl].uv = ((vx + half) / (2 * half), (vy + hh) / (2 * hh))
        f1 = bm.faces.new((a[2], b[2], b[0], a[0]))
        f2 = bm.faces.new((a[1], b[1], b[3], a[3]))
        f1.material_index = f2.material_index = 1
    fe1 = bm.faces.new((cols[0][2], cols[0][0], cols[0][1], cols[0][3]))
    fe2 = bm.faces.new((cols[-1][0], cols[-1][2], cols[-1][3], cols[-1][1]))
    fe1.material_index = fe2.material_index = 1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    spread = new_obj("NotebookSpread", finish_mesh(bm, "NotebookSpread", smooth=True, sharp_angle=50),
                     [_mat_notebook_paper(), pages], parent=nb)
    cover_mat = _mat_cover("NotebookCover", (0.03, 0.035, 0.045))
    box_obj("NotebookCover", (2 * half + 0.008, 2 * hh + 0.008, 0.0024), loc=(0, 0, 0.0012), bevel=0.001,
            mat=cover_mat, parent=nb)

    # ручка
    pen_body = principled("PenBody", color=(0.012, 0.016, 0.04), rough=0.18, Coat_Weight=0.6, Coat_Roughness=0.05)
    chrome = principled("Chrome", color=(0.75, 0.75, 0.77), rough=0.14, metallic=1.0)
    pen = empty("Pen", loc=(0.075, -0.02, 0.0138), rot=(0, 0, math.radians(38)), parent=nb)
    bm = bmesh.new()
    prof = [(0.0, 0.0), (0.0009, 0.0012), (0.0032, 0.012), (0.0046, 0.019), (0.0048, 0.024),
            (0.0048, 0.118), (0.0044, 0.1195), (0.0044, 0.138), (0.0036, 0.1405), (0.0, 0.141)]
    faces = lathe(bm, prof, seg=28)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:
        zc = f.calc_center_median().z
        f.material_index = 1 if (zc < 0.019 or zc > 0.1195) else 0
    add_box(bm, (0.0012, 0.003, 0.036), center=(0.0054, 0, 0.119), bevel=0.0005, seg=1, mat_index=1)
    pen_mesh = new_obj("PenMesh", finish_mesh(bm, "PenMesh", smooth=True, sharp_angle=35), [pen_body, chrome],
                       rot=(0, math.radians(90), 0), loc=(-0.07, 0, 0), parent=pen)
    env.update(notebook=nb, pen=pen)

    # --- чашка ---------------------------------------------------------------
    mug = empty("Mug", loc=(0.265, 0.205, DESK_Z), rot=(0, 0, math.radians(-48)))
    bm = bmesh.new()
    prof = [(0.0, 0.0), (0.031, 0.0), (0.0355, 0.0015), (0.0385, 0.006), (0.040, 0.014), (0.0408, 0.060),
            (0.0408, 0.089), (0.0402, 0.0915), (0.0388, 0.0922), (0.0374, 0.0912), (0.0370, 0.088),
            (0.0366, 0.016), (0.0345, 0.009), (0.028, 0.0065), (0.0, 0.0065)]
    lathe(bm, prof, seg=64)
    # ручка: еліптичний перетин уздовж дуги в площині XZ
    R, zc, xc = 0.026, 0.049, 0.0385
    rings = []
    n_arc, n_sec = 22, 14
    for k in range(n_arc + 1):
        th = math.radians(-104 + 208 * k / n_arc)
        c = Vector((xc + R * math.cos(th) * 0.92, 0, zc + R * math.sin(th)))
        radial = Vector((math.cos(th), 0, math.sin(th)))
        ring = []
        for s in range(n_sec):
            ph = 2 * math.pi * s / n_sec
            ring.append(bm.verts.new(c + radial * (0.0042 * math.cos(ph)) + Vector((0, 0.0068 * math.sin(ph), 0))))
        rings.append(ring)
    for a, b in zip(rings[:-1], rings[1:]):
        for s in range(n_sec):
            t = (s + 1) % n_sec
            bm.faces.new((a[s], a[t], b[t], b[s]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mug_mesh = new_obj("MugMesh", finish_mesh(bm, "MugMesh", smooth=True, sharp_angle=70), _mat_ceramic(), parent=mug)
    coffee = principled("Coffee", color=(0.02, 0.009, 0.004), rough=0.03, IOR=1.33)
    cyl_obj("MugCoffee", 0.0369, 0.001, loc=(0, 0, 0.071), seg=48, mat=coffee, parent=mug)
    env.update(mug=mug)

    # --- ноутбук (закритий) --------------------------------------------------
    alu = _mat_aluminium()
    lap = empty("Laptop", loc=(0.505, -0.155, DESK_Z), rot=(0, 0, math.radians(-9)))
    bm = bmesh.new()
    outline = rounded_rect(0.305, 0.214, 0.012, seg=10)
    add_prism(bm, outline, 0.0010, 0.0076, 0, bevel_top=0.0006, bevel_bottom=0.0030, seg=3)
    add_prism(bm, rounded_rect(0.303, 0.212, 0.011, seg=10), 0.0074, 0.0082, 1)
    add_prism(bm, outline, 0.0080, 0.0150, 0, bevel_top=0.0018, bevel_bottom=0.0005, seg=3)
    # гумові ніжки
    for sx in (-1, 1):
        for sy in (-1, 1):
            add_cylinder(bm, 0.006, 0.0, 0.0012, seg=16, center=(sx * 0.125, sy * 0.085), mat_index=1)
    lap_mesh = new_obj("LaptopMesh", finish_mesh(bm, "LaptopMesh", smooth=True, sharp_angle=50),
                       [alu, principled("LaptopSeam", color=(0.01, 0.01, 0.011), rough=0.6)], parent=lap)
    weighted_normals(lap_mesh)
    env.update(laptop=lap)

    # --- стікери й маркер ----------------------------------------------------
    sticky_mat = principled("StickyNotes", color=(0.80, 0.50, 0.09), rough=0.85)
    sticky = box_obj("StickyNotes", (0.076, 0.076, 0.011), loc=(-0.235, 0.215, DESK_Z + 0.0055),
                     rot=(0, 0, math.radians(11)), bevel=0.0008, seg=1, mat=sticky_mat)
    marker_body = principled("MarkerBody", color=(0.035, 0.035, 0.038), rough=0.4)
    marker_cap = principled("MarkerCap", color=(0.85, 0.62, 0.08), rough=0.35)
    mk = empty("Marker", loc=(-0.15, 0.265, DESK_Z + 0.0085), rot=(0, 0, math.radians(-17)))
    cyl_obj("MarkerBodyMesh", 0.0085, 0.085, seg=24, bevel=0.0015, mat=marker_body, parent=mk,
            rot=(0, math.radians(90), 0), loc=(-0.06, 0, 0))
    cyl_obj("MarkerCapMesh", 0.0092, 0.04, seg=24, bevel=0.0015, mat=marker_cap, parent=mk,
            rot=(0, math.radians(90), 0), loc=(0.0255, 0, 0))
    env.update(sticky=sticky, marker=mk)

    # --- полиця з книжками на лівій стіні ------------------------------------
    shelf_wood = wood_material("ShelfWood", dark=(0.06, 0.03, 0.014), mid=(0.15, 0.08, 0.036),
                               light=(0.23, 0.13, 0.06), grain_axis="Y", rough=0.4, coat=0.2)
    sx = ROOM_X[0]
    shelf = box_obj("Shelf", (0.22, 1.1, 0.03), loc=(sx + 0.11, 0.25, 1.52), bevel=0.003, mat=shelf_wood)
    rnd = random.Random(5)
    y = -0.22
    cols = [(0.16, 0.022, 0.026), (0.018, 0.035, 0.085), (0.022, 0.065, 0.048), (0.42, 0.37, 0.27),
            (0.05, 0.05, 0.055), (0.30, 0.12, 0.03), (0.5, 0.48, 0.44)]
    i = 0
    while y < 0.40:
        t = rnd.uniform(0.022, 0.05)
        h = rnd.uniform(0.2, 0.27)
        d = rnd.uniform(0.14, 0.18)
        lean = math.radians(rnd.uniform(-1.5, 1.5))
        cm = _mat_cover("ShelfBook%d" % i, cols[i % len(cols)])
        box_obj("ShelfBook%d" % i, (d, t, h), loc=(sx + 0.02 + d / 2, y + t / 2, 1.535 + h / 2), rot=(lean, 0, 0),
                bevel=0.0015, mat=cm)
        y += t + 0.002
        i += 1
    # невелика ваза
    bm = bmesh.new()
    prof = [(0.0, 0.0), (0.03, 0.0), (0.045, 0.02), (0.05, 0.06), (0.036, 0.11), (0.022, 0.135),
            (0.024, 0.15), (0.021, 0.15), (0.019, 0.136), (0.0, 0.12)]
    lathe(bm, prof, seg=48)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    new_obj("Vase", finish_mesh(bm, "Vase", smooth=True, sharp_angle=70),
            principled("VaseClay", color=(0.20, 0.09, 0.05), rough=0.6), loc=(sx + 0.11, 0.60, 1.535))
    env.update(shelf=shelf)


def _build_chair(env):
    fabric = _mat_fabric("ChairFabric", (0.035, 0.037, 0.042))
    metal = _mat_black_metal("ChairMetal")
    root = empty("Chair", loc=(0.0, -0.55, 0.0))
    seat = box_obj("ChairSeat", (0.46, 0.44, 0.06), loc=(0, 0, 0.43), bevel=0.022, seg=4, mat=fabric, parent=root)
    back = box_obj("ChairBack", (0.42, 0.05, 0.36), loc=(0, -0.235, 0.78), rot=(math.radians(-9), 0, 0),
                   bevel=0.02, seg=4, mat=fabric, parent=root)
    for sx in (-1, 1):
        for sy in (-1, 1):
            tube_between("ChairLeg", (sx * 0.19, sy * 0.18, 0.41), (sx * 0.23, sy * 0.22, 0.0), 0.011,
                         mat=metal, parent=root, bevel=0.002)
        tube_between("ChairBackPost", (sx * 0.16, -0.20, 0.42), (sx * 0.16, -0.245, 0.66), 0.010,
                     mat=metal, parent=root, bevel=0.002)
    env.update(chair=root, chair_seat=seat, chair_back=back, chair_seat_z=0.46)


# ----------------------------------------------------------------------------
# Збирання
# ----------------------------------------------------------------------------

def build_env(collection=None):
    """Будує все оточення. Повертає dict із ключовими об'єктами та джерелами світла."""
    butil.set_collection(collection)
    env = {}
    env["world"] = _setup_world()
    _build_room(env)
    _build_window(env)
    _build_city(env)
    _build_desk(env)
    _build_lamp(env)
    _build_props(env)
    _build_chair(env)
    env["free_zone"] = {"x": (-0.25, 0.25), "y": (-0.30, 0.05), "z": DESK_Z}
    butil.set_collection(None)
    return env


def set_city_strength(env, value):
    env["city_mat"].node_tree.nodes["CityStrength"].outputs[0].default_value = value


def set_lamp(env, power=None, bulb=None):
    """power — Вт точкового джерела лампи; bulb — сила емісії видимої лампочки."""
    if power is not None:
        env["lamp_light"].data.energy = power
    if bulb is not None:
        env["lamp_bulb_mat"].node_tree.nodes["Emission"].inputs["Strength"].default_value = bulb
