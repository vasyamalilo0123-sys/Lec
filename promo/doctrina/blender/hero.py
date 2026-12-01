"""Герой за столом: тіло, одяг, волосся, поза, телефон у правій руці."""
import bpy, math, os
from mathutils import Vector, Matrix, Quaternion
import human, rigtools as rt, grip, looks, wardrobe

X = (1, 0, 0)
Y = (0, 1, 0)
Z = (0, 0, 1)

POSE = dict(
    hip=(0.0, -0.50, 0.555),          # світова точка між кульшовими суглобами
    lean=(4, 3, 3, 3, 2),             # spine05..spine01, нахил уперед
    neck=(5, 5, 4), head=9,          # погляд униз, на телефон
    head_turn=0.0,
    thigh=-82, knee=84, knee_spread=7,
    phone_pos=(0.04, -0.03, 0.93),
    phone_face=0.92,                  # 1 = екран точно на очі, 0 = лежить горизонтально
    phone_slant=-7.0,                 # нахил верху телефона вбік
    left_hand=(-0.20, -0.16, 0.766), left_dir=(0.55, 0.83, 0.0),
    elbow_r=(0.75, -0.35, -0.6), elbow_l=(-0.8, -0.3, -0.5),
)


def build(pose=None, phone_obj=None, subsurf=2, hair=True, quality=1.0, garments=True):
    P = dict(POSE)
    P.update(pose or {})
    h = human.build_human(subsurf=subsurf)
    body, eyes, rig, J = h["body"], h["eyes"], h["rig"], h["joints"]

    # --- матеріали тіла ------------------------------------------------------
    looks.paint_body_attributes(body, J)
    body.data.materials.append(looks.skin_material(os.path.join(human.DATA, "textures")))
    rad = looks.paint_eye_attributes(eyes, J)
    eyes.data.materials.append(looks.eye_material(rad))
    hair_mat = looks.hair_material()
    body.data.materials.append(hair_mat)

    # --- одяг (маски в позі спокою: герой дивиться в −Y, зріст по Z) ----------
    dom = wardrobe.dominant(body)
    me = body.data
    neck_z = J["neck"].z if "neck" in J else 1.47
    top, bottom = set(), set()
    for v in me.vertices:
        g = dom[v.index]
        z = v.co.z
        torso = g.startswith(("spine", "breast", "clavicle", "shoulder", "upperarm",
                              "lowerarm", "root", "pelvis", "neck01"))
        if torso and z > 0.90 and z < neck_z + 0.012:
            top.add(v.index)
        if z < 0.99 and g.startswith(("upperleg", "lowerleg", "pelvis", "root", "spine05", "spine04")):
            bottom.add(v.index)
    g_top = g_bot = None
    if garments:
        sweat = looks.fabric_material("Sweatshirt", (0.36, 0.345, 0.32), heather=0.22,
                                      scale=1100.0, sheen=0.6, bump=0.3, wrinkle=0.55)
        denim = looks.fabric_material("Trousers", (0.035, 0.04, 0.05), heather=0.3,
                                      scale=1400.0, sheen=0.2, bump=0.4, wrinkle=0.4)
        g_top = wardrobe.make_garment(body, rig, "Hero_Sweatshirt", top, offset=0.009,
                                      smooth=5, thickness=0.0035, material=sweat)
        g_bot = wardrobe.make_garment(body, rig, "Hero_Trousers", bottom - top, offset=0.006,
                                      smooth=3, thickness=0.002, material=denim)
        wardrobe.hide_under(body, top | bottom, rings=2)

    # --- волосся ------------------------------------------------------------
    wardrobe.scalp_groups(body, J)
    looks.paint_scalp_attribute(body)
    if hair:
        wardrobe.add_hair(body, 1, count=int(16000 * quality))
        wardrobe.add_brows(body, 1)

    # --- поза ---------------------------------------------------------------
    B = rig.data.bones
    hip_rest = (B["upperleg01.L"].head_local + B["upperleg01.R"].head_local) / 2
    rig.rotation_euler = (0, 0, math.pi)
    Rz = Matrix.Rotation(math.pi, 4, "Z")
    rig.location = Vector(P["hip"]) - (Rz @ hip_rest)

    # хват добираємо першим, поки все тіло в позі спокою
    M_rest, thumb = grip.apply(rig, body, "R")
    bpy.context.view_layer.update()

    for bn, a in zip(("spine05", "spine04", "spine03", "spine02", "spine01"), P["lean"]):
        rt.bend(rig, bn, X, a)
    for bn, a in zip(("neck01", "neck02", "neck03"), P["neck"]):
        rt.bend(rig, bn, X, a)
    rt.bend(rig, "head", X, P["head"])
    if P["head_turn"]:
        rt.bend(rig, "neck02", Z, P["head_turn"] * 0.5)
        rt.bend(rig, "head", Z, P["head_turn"] * 0.5)
    for s, sg in (("L", 1), ("R", -1)):
        rt.bend(rig, "upperleg01." + s, X, P["thigh"])
        rt.bend(rig, "upperleg01." + s, Y, sg * P["knee_spread"])
        rt.bend(rig, "lowerleg01." + s, X, P["knee"])

    if phone_obj is None:
        bpy.ops.mesh.primitive_cube_add(size=1)
        phone_obj = bpy.context.active_object
        phone_obj.name = "PhoneProxy"
        phone_obj.scale = (grip.PW, grip.PH, grip.PT)
        bpy.ops.object.transform_apply(scale=True)

    # бажане положення телефона у світі
    bpy.context.view_layer.update()
    eye_w = rig.matrix_world @ rig.pose.bones["head"].matrix @ (
        rig.data.bones["head"].matrix_local.inverted() @ ((J["l-eye"] + J["r-eye"]) / 2))
    C = Vector(P["phone_pos"])
    to_eye = (eye_w - C).normalized()
    zf = (to_eye * P["phone_face"] + Vector(Z) * (1 - P["phone_face"])).normalized()
    side = Vector(X)
    up = zf.cross(side).normalized()
    if up.z < 0:
        up = -up
    up = Quaternion(zf, math.radians(P["phone_slant"])) @ up
    xr = up.cross(zf).normalized()
    Mp = Matrix.Identity(4)
    for k, v in enumerate((xr, up, zf)):
        Mp[0][k], Mp[1][k], Mp[2][k] = v.x, v.y, v.z
    Mp[0][3], Mp[1][3], Mp[2][3] = C.x, C.y, C.z

    # ціль ІК правої кисті
    wb = B["wrist.R"]
    Bm = wb.matrix_local
    P_arm = rig.matrix_world.inverted() @ Mp @ M_rest.inverted() @ Bm
    bpy.context.view_layer.update()
    rt.solve_arm(rig, "R", P_arm, P["elbow_r"])

    # ліва кисть лежить на столі долонею вниз
    O, d, r, n = rt.hand_frame(rig, "L")
    Dw = Vector(P["left_dir"]).normalized()
    Nw = Vector((0, 0, -1))
    hand = 1.0 if r.cross(d).dot(n) > 0 else -1.0
    Rw = Dw.cross(Nw) * hand
    A = Matrix((r, d, n)).transposed()
    Bw = Matrix((Rw, Dw, Nw)).transposed()
    Q = (Bw @ A.inverted()).to_4x4()
    wl = B["wrist.L"]
    Pw = Matrix.Translation(Vector(P["left_hand"])) @ Q @ wl.matrix_local.to_3x3().to_4x4()
    rt.solve_arm(rig, "L", rig.matrix_world.inverted() @ Pw, P["elbow_l"])
    rt.curl_fingers(rig, "L", {2: (8, 14, 8, 5), 3: (12, 18, 10, 0),
                               4: (16, 22, 12, -3), 5: (20, 24, 12, -8)})

    # погляд — на екран телефона
    # (ціль відсунуто за телефон: на 30 см очі сходяться так, що в кадрі це
    # читається як косоокість)
    Cl = rig.matrix_world.inverted() @ C
    bpy.context.view_layer.update()
    mid = (rig.pose.bones["eye.L"].head + rig.pose.bones["eye.R"].head) / 2
    far = mid + (Cl - mid).normalized() * 1.6
    for en in ("eye.L", "eye.R"):
        rt.aim_axis(rig, en, (0, -1, 0), far - rig.pose.bones[en].head)

    rt.parent_to_bone_keep(phone_obj, rig, "wrist.R", M_rest)
    bpy.context.view_layer.update()
    return dict(h, top=g_top, trousers=g_bot, top_set=top, bottom_set=bottom - top, phone=phone_obj, phone_world=Mp,
                eye_world=eye_w, thumb=thumb,
                phone_rest=M_rest, pose=P)
