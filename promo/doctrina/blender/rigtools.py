"""Позування героя: згинання кісток у системі координат пози спокою,
анатомічна система кисті, хват телефона, ІК рук."""
import bpy, math
from mathutils import Vector, Matrix, Quaternion


def bend(rig, bone, axis, deg):
    """Повернути кістку довкола осі, заданої в просторі арматури в позі спокою
    (ієрархічно: вісь «їде» разом із батьком). Додається до наявного повороту."""
    pb = rig.pose.bones[bone]
    pb.rotation_mode = "QUATERNION"
    R = pb.bone.matrix_local.to_3x3()
    q_arm = Quaternion(Vector(axis).normalized(), math.radians(deg))
    q_loc = (R.inverted() @ q_arm.to_matrix() @ R).to_quaternion()
    pb.rotation_quaternion = q_loc @ pb.rotation_quaternion


def reset(rig):
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)


def hand_frame(rig, side="R"):
    """Анатомічна система кисті в позі спокою (простір арматури):
    O — центр долоні, d — до пальців, r — у бік великого пальця, n — із долоні."""
    B = rig.data.bones
    w = B["wrist." + side].head_local
    i = B["finger2-1." + side].head_local
    p = B["finger5-1." + side].head_local
    m = B["finger3-1." + side].head_local
    O = (w + i + p) / 3
    d = (m - w).normalized()
    r = (i - p)
    r = (r - d * r.dot(d)).normalized()
    n = d.cross(r).normalized()
    # знак n: кінчик великого пальця в позі спокою лежить з долонного боку
    t = B["finger1-3." + side].tail_local
    if (t - O).dot(n) < 0:
        n = -n
    return O, d, r, n


def frame_matrix(O, d, r, n):
    """Матриця 4x4: стовпці X=r, Y=d, Z=n (може бути лівою — лише для переходів)."""
    M = Matrix.Identity(4)
    for k, v in enumerate((r, d, n)):
        M[0][k], M[1][k], M[2][k] = v.x, v.y, v.z
    M[0][3], M[1][3], M[2][3] = O.x, O.y, O.z
    return M


def curl_fingers(rig, side, spec):
    """spec: {номер пальця: (mcp, pip, dip, розведення)} у градусах.
    Згин — довкола осі r (у бік долоні), розведення — довкола n."""
    O, d, r, n = hand_frame(rig, side)
    # напрям згину: додатний кут має вести кінчик у бік n
    def flex_axis():
        q = Quaternion(r, math.radians(10))
        return r if (q @ d).dot(n) > 0 else -r
    ax = flex_axis()
    for f, vals in spec.items():
        mcp, pip, dip = vals[:3]
        spread = vals[3] if len(vals) > 3 else 0.0
        names = ["finger%d-%d.%s" % (f, k, side) for k in (1, 2, 3)]
        if spread:
            bend(rig, names[0], n, spread)
        bend(rig, names[0], ax, mcp)
        bend(rig, names[1], ax, pip)
        bend(rig, names[2], ax, dip)


def pose_thumb(rig, side, opp=0.0, flex1=0.0, flex2=0.0, flex3=0.0, abd=0.0,
               twist=0.0):
    """Великий палець: opp — приведення через долоню (довкола d),
    abd — відведення від долоні (довкола r), flexN — згин суглобів."""
    O, d, r, n = hand_frame(rig, side)
    B = rig.data.bones
    b1 = B["finger1-1." + side]
    t = (b1.tail_local - b1.head_local).normalized()
    # вісь згину великого пальця: перпендикулярна до нього й до нормалі долоні
    fa = t.cross(n).normalized()
    q = Quaternion(fa, math.radians(10))
    if (q @ t).dot(-r) < 0:      # згин веде палець через долоню, до мізинця
        fa = -fa
    names = ["finger1-%d.%s" % (k, side) for k in (1, 2, 3)]
    if opp:
        bend(rig, names[0], d, opp)
    if abd:
        bend(rig, names[0], r, abd)
    if twist:
        bend(rig, names[0], t, twist)
    bend(rig, names[0], fa, flex1)
    bend(rig, names[1], fa, flex2)
    bend(rig, names[2], fa, flex3)


def phone_in_hand(rig, side, top_tilt=15.0, off=(0.0, 0.0, 0.0), roll=0.0,
                  pitch=0.0):
    """Матриця телефона в просторі арматури (поза спокою кисті).
    Верх телефона ~ у бік великого пальця (r), екран дивиться з долоні (n).
    off = (уздовж r, уздовж d, уздовж n) від центру долоні, метри."""
    O, d, r, n = hand_frame(rig, side)
    a = math.radians(top_tilt)
    up = (r * math.cos(a) + d * math.sin(a)).normalized()   # +Y телефона
    z = n
    if roll:
        z = Quaternion(up, math.radians(roll)) @ z
    x = up.cross(z).normalized()
    if pitch:
        q = Quaternion(x, math.radians(pitch))
        up, z = q @ up, q @ z
    pos = O + r * off[0] + d * off[1] + n * off[2]
    M = Matrix.Identity(4)
    for k, v in enumerate((x, up, z)):
        M[0][k], M[1][k], M[2][k] = v.x, v.y, v.z
    M[0][3], M[1][3], M[2][3] = pos.x, pos.y, pos.z
    return M


def parent_to_bone_keep(ob, rig, bone, M_arm_rest):
    """Прив'язати об'єкт до кістки так, щоб у позі спокою він мав матрицю
    M_arm_rest у просторі арматури."""
    ob.parent = rig
    ob.parent_type = "BONE"
    ob.parent_bone = bone
    b = rig.data.bones[bone]
    # простір «кістка-батько»: початок у хвості кістки
    Mb = b.matrix_local.copy()
    Mtail = Mb @ Matrix.Translation((0, b.length, 0))
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Mtail.inverted() @ M_arm_rest


def add_arm_ik(rig, side, target, pole=None, chain=5, rotation=True):
    pb = rig.pose.bones["wrist." + side]
    c = pb.constraints.new("IK")
    c.target = target
    c.chain_count = chain
    c.use_rotation = rotation
    c.iterations = 800
    c.orient_weight = 1.0
    if pole is not None:
        c.pole_target = pole
    return c


def look_at(obj, pos, target, roll=0.0):
    obj.location = Vector(pos)
    d = Vector(target) - Vector(pos)
    q = d.to_track_quat("-Z", "Y")
    if roll:
        q = q @ Quaternion((0, 0, 1), math.radians(roll))
    obj.rotation_euler = q.to_euler()


def _aim(rig, bone, direction):
    """Навести кістку (вісь Y) уздовж direction (простір арматури), мінімальним поворотом."""
    pb = rig.pose.bones[bone]
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (1, 0, 0, 0)
    bpy.context.view_layer.update()
    M0 = pb.matrix.copy()
    y0 = (M0.to_3x3() @ Vector((0, 1, 0))).normalized()
    q = y0.rotation_difference(Vector(direction).normalized())
    R = q.to_matrix() @ M0.to_3x3()
    M = R.to_4x4()
    M.translation = M0.translation
    pb.matrix = M
    bpy.context.view_layer.update()


def solve_arm(rig, side, wrist_matrix_arm, pole_world, twist_share=0.65):
    """Аналітична ІК руки: плече → лікоть → зап'ясток. wrist_matrix_arm — бажана
    матриця кістки зап'ястка в просторі арматури; pole_world — куди дивиться лікоть."""
    B = rig.data.bones
    P = rig.pose.bones
    names = ["upperarm01." + side, "upperarm02." + side, "lowerarm01." + side,
             "lowerarm02." + side, "wrist." + side]
    for nm in names:
        P[nm].rotation_mode = "QUATERNION"
        P[nm].rotation_quaternion = (1, 0, 0, 0)
    for c in list(P[names[4]].constraints):
        P[names[4]].constraints.remove(c)
    bpy.context.view_layer.update()
    L1 = (B[names[2]].head_local - B[names[0]].head_local).length
    L2 = (B[names[4]].head_local - B[names[2]].head_local).length
    S = P[names[0]].head.copy()
    W = wrist_matrix_arm.translation.copy()
    v = W - S
    dist = min(v.length, (L1 + L2) * 0.999)
    u = v.normalized()
    W = S + u * dist
    a = (L1 * L1 - L2 * L2 + dist * dist) / (2 * dist)
    hgt = math.sqrt(max(L1 * L1 - a * a, 0.0))
    pole = rig.matrix_world.inverted().to_3x3() @ Vector(pole_world)
    perp = (pole - u * pole.dot(u)).normalized()
    E = S + u * a + perp * hgt
    _aim(rig, names[0], E - S)
    # друга половина плеча — на тій самій осі
    _aim(rig, names[1], E - P[names[1]].head)
    _aim(rig, names[2], W - P[names[2]].head)
    _aim(rig, names[3], W - P[names[3]].head)
    # кисть: точна орієнтація, частину скруту віддаємо передпліччю
    pw = P[names[4]]
    Mw = wrist_matrix_arm.copy()
    Mw.translation = pw.head
    pw.matrix = Mw
    bpy.context.view_layer.update()
    q = pw.rotation_quaternion.copy()
    # скрут довкола осі передпліччя (Y батька ~ Y кисті у спокої)
    axis_local = (B[names[4]].matrix_local.to_3x3().inverted()
                  @ (B[names[3]].matrix_local.to_3x3() @ Vector((0, 1, 0)))).normalized()
    proj = Vector((q.x, q.y, q.z)).dot(axis_local)
    tw = Quaternion((q.w, *(axis_local * proj)))
    if tw.magnitude > 1e-8:
        tw.normalize()
        ang = 2 * math.atan2(Vector((tw.x, tw.y, tw.z)).dot(axis_local), tw.w)
        if ang > math.pi:
            ang -= 2 * math.pi
        if ang < -math.pi:
            ang += 2 * math.pi
        pl = P[names[3]]
        pl.rotation_quaternion = Quaternion((0, 1, 0), ang * twist_share) @ pl.rotation_quaternion
        bpy.context.view_layer.update()
        Mw.translation = pw.head
        pw.matrix = Mw
        bpy.context.view_layer.update()
    return E


def aim_axis(rig, bone, rest_axis, direction):
    """Повернути кістку так, щоб вісь rest_axis (простір арматури в позі спокою)
    дивилася вздовж direction (простір арматури, поточна поза)."""
    pb = rig.pose.bones[bone]
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (1, 0, 0, 0)
    bpy.context.view_layer.update()
    M0 = pb.matrix.copy()
    f0 = (M0.to_3x3() @ (pb.bone.matrix_local.to_3x3().inverted() @ Vector(rest_axis))).normalized()
    q = f0.rotation_difference(Vector(direction).normalized())
    M = (q.to_matrix() @ M0.to_3x3()).to_4x4()
    M.translation = M0.translation
    pb.matrix = M
    bpy.context.view_layer.update()
