"""Doctrina promo v2 — 60 s, 9:16, 30 fps. Procedural Blender 5.x scene.

Run:   python3 scene.py --stills 3 10 16 ...   (seconds; quick checks)
       python3 scene.py --render START END     (frame range, PNG sequence)
       python3 scene.py --save out.blend

Skills applied
  3D / animation : animation-direction (anim_lib), blender-pro-workflow, blender-cameras,
                   blender-lighting, blender-materials, blender-rendering,
                   blender-compositing-nodes, orbital-hud-motion, animation-quality-gate
  design         : impeccable (no eyebrow labels, no hero-metric template, no progress ring
                   standing in for content, sourced display face), taste-skill (no violet,
                   the product's own UI in one app frame, one authored moment per section),
                   apple-design / emil-apple-design (size-specific tracking, weight hierarchy)
  motion         : emil-design-eng (custom curves, never from scale 0, exits faster than
                   entrances), choreograph (lead/support/decoration, non-uniform stagger,
                   exits together, secondary synced to the lead's moment), motion-design
                   (premium personality, three layers: primary/secondary/ambient, whip
                   transitions with motion blur)
"""
import sys, math, random, os
sys.path.insert(0, '/root/.claude/skills/claude-animation/scripts')
import bpy
from mathutils import Vector, Matrix
from bpy_extras import anim_utils
import anim_lib as A

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('PROMO_OUT', os.path.join(HERE, 'frames'))
FONT_DIR = os.path.join(HERE, 'fonts')

# --- Blender 5 layered-action fix for anim_lib.get_fcurve -------------------
def _get_fcurve(id_data, data_path, index=0, group="", action_name=None):
    A.ensure_action(id_data, action_name)
    ad = id_data.animation_data
    act = ad.action
    if ad.action_slot is None:
        ad.action_slot = act.slots.new(id_type=id_data.id_type, name=id_data.name)
    cb = anim_utils.action_ensure_channelbag_for_slot(act, ad.action_slot)
    fc = cb.fcurves.find(data_path, index=index)
    if fc is None:
        fc = cb.fcurves.new(data_path, index=index)
    return fc
A.get_fcurve = _get_fcurve

FPS = 30
def F(s):
    return int(round(1 + s * FPS))

random.seed(7)

# ---------------------------------------------------------------------------
# palette — one accent (mint), coral for "wrong / forgetting", warm paper, no violet
# ---------------------------------------------------------------------------
def hexc(h, a=1.0):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (*c, a)

MINT = hexc('34F0C0'); CORAL = hexc('FF6A6A'); AMBER = hexc('FFC857')
SKY = hexc('5CC8FF'); PAPER = hexc('ECE7DC'); WHITE = hexc('F3F5F7')
GREY = hexc('8A939F'); DIM = hexc('5B6470'); INK = hexc('0C1118'); BG = hexc('040608')

# motion constants (emil-design-eng / motion-design "Premium")
EASE_OUT = (0.23, 1.0, 0.32, 1.0)      # entrances
EASE_IO = (0.77, 0.0, 0.175, 1.0)      # on-screen moves, camera whips
EASE_EXIT = (0.55, 0.0, 0.85, 0.35)    # exits: quick, accelerate away
EASE_SOFT = (0.4, 0.0, 0.2, 1.0)       # ambient / slow camera drift

GAP = 60.0
def SZ(k):
    return -GAP * k

# ---------------------------------------------------------------------------
# keyframes with CSS-style cubic-bezier segments
# ---------------------------------------------------------------------------
def _kp(fc, frame):
    for kp in fc.keyframe_points:
        if abs(kp.co.x - frame) < 1e-3:
            return kp
    return None

def seg(idd, path, f0, f1, v0, v1, curve=EASE_OUT, index=0):
    """One animated segment f0->f1 whose timing follows cubic-bezier(curve)."""
    if f1 <= f0:
        f1 = f0 + 1
    fc = A.get_fcurve(idd, path, index=index)
    for f, v in ((f0, v0), (f1, v1)):
        kp = _kp(fc, f)
        if kp is None:
            kp = fc.keyframe_points.insert(float(f), float(v), options={'FAST'})
        kp.co.y = v
        kp.interpolation = 'BEZIER'
        kp.handle_left_type = 'FREE'; kp.handle_right_type = 'FREE'
    a, b = _kp(fc, f0), _kp(fc, f1)
    dt, dv = f1 - f0, v1 - v0
    x1, y1, x2, y2 = curve
    a.handle_right = (f0 + x1 * dt, v0 + y1 * dv)
    b.handle_left = (f0 + x2 * dt, v0 + y2 * dv)
    if tuple(a.handle_left) == tuple(a.co) or a.handle_left[0] >= f0:
        a.handle_left = (f0 - 1, v0)
    b.handle_right = (f1 + 1, v1)
    fc.update()

def hold(idd, path, f, v, index=0):
    seg(idd, path, f, f + 1, v, v, EASE_SOFT, index)

def kv(idd, path, frame, value, index=0, interp='BEZIER', easing='AUTO'):
    A.key(idd, path, frame, value, index=index, interp=interp, easing=easing)

ALPHA = 'nodes["MIX"].inputs[0].default_value'

def alpha(obj_or_mat, f0, f1, v0, v1, curve=EASE_OUT):
    m = obj_or_mat if isinstance(obj_or_mat, bpy.types.Material) else obj_or_mat.active_material
    seg(m.node_tree, ALPHA, f0, f1, v0, v1, curve)

def strength_key(mat, frame, value):
    kv(mat.node_tree, 'nodes["EM"].inputs[1].default_value', frame, value)

# ---------------------------------------------------------------------------
# scene + render
# ---------------------------------------------------------------------------
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, 60 * FPS
    sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
    sc.render.resolution_percentage = int(os.environ.get('PROMO_PCT', '100'))
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = int(os.environ.get('PROMO_SPP', '14'))
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.04
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces = 3
    sc.cycles.diffuse_bounces = 1
    sc.cycles.glossy_bounces = 1
    sc.cycles.transmission_bounces = 1
    sc.cycles.transparent_max_bounces = 8
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.render.use_persistent_data = True
    # motion-design / emil-apple-design: blur encodes speed on whips
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    sc.view_settings.view_transform = 'AgX'
    try:
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    w = bpy.data.worlds.new('W'); sc.world = w
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = BG
    return sc

def compositor(sc):
    ng = bpy.data.node_groups.new('Comp', 'CompositorNodeTree')
    ng.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    n = ng.nodes
    rl = n.new('CompositorNodeRLayers')
    gl = n.new('CompositorNodeGlare')
    for k, v in (('Type', 'Bloom'), ('Quality', 'High')):
        try:
            gl.inputs[k].default_value = v
        except Exception as e:
            print('glare', k, e)
    gl.inputs['Threshold'].default_value = 0.6
    gl.inputs['Strength'].default_value = 0.45
    gl.inputs['Size'].default_value = 0.6
    out = n.new('NodeGroupOutput')
    ng.links.new(rl.outputs['Image'], gl.inputs['Image'])
    ng.links.new(gl.outputs[0], out.inputs[0])
    sc.compositing_node_group = ng
    sc.render.compositor_device = 'CPU'
    sc.render.compositor_denoise_device = 'CPU'
    sc.render.use_compositing = os.environ.get('PROMO_COMP', '1') == '1'

# ---------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------
def mat_em(color, strength=1.0, name='em', a=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    o = nt.nodes.new('ShaderNodeOutputMaterial')
    e = nt.nodes.new('ShaderNodeEmission'); e.name = 'EM'
    e.inputs[0].default_value = color; e.inputs[1].default_value = strength
    t = nt.nodes.new('ShaderNodeBsdfTransparent')
    mx = nt.nodes.new('ShaderNodeMixShader'); mx.name = 'MIX'
    mx.inputs[0].default_value = a
    nt.links.new(t.outputs[0], mx.inputs[1]); nt.links.new(e.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], o.inputs[0])
    return m

def mat_surface(color, rough=0.35, name='surf', em=None, em_str=0.0, coat=0.25):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = color
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat
    if em:
        b.inputs['Emission Color'].default_value = em
        b.inputs['Emission Strength'].default_value = em_str
    return m

def mat_card():
    m = bpy.data.materials.new('card')
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = nt.nodes; L = nt.links
    out = N.new('ShaderNodeOutputMaterial')
    tc = N.new('ShaderNodeTexCoord')
    sep = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['UV'], sep.inputs[0])
    def math_(op, a, b=None):
        nd = N.new('ShaderNodeMath'); nd.operation = op
        for i, x in enumerate((a, b)):
            if x is None: continue
            if isinstance(x, float): nd.inputs[i].default_value = x
            else: L.new(x, nd.inputs[i])
        return nd.outputs[0]
    du = math_('ABSOLUTE', math_('SUBTRACT', sep.outputs[0], 0.5))
    dv = math_('ABSOLUTE', math_('SUBTRACT', sep.outputs[1], 0.5))
    border = math_('GREATER_THAN', math_('MAXIMUM', du, dv), 0.455)
    v = sep.outputs[1]
    st = math_('GREATER_THAN', math_('FRACT', math_('MULTIPLY', v, 9.0)), 0.62)
    band = math_('MULTIPLY', math_('GREATER_THAN', v, 0.30), math_('LESS_THAN', v, 0.80))
    inx = math_('MULTIPLY', math_('GREATER_THAN', sep.outputs[0], 0.16), math_('LESS_THAN', sep.outputs[0], 0.80))
    lines = math_('MULTIPLY', math_('MULTIPLY', st, band), inx)
    mask = math_('MAXIMUM', border, math_('MULTIPLY', lines, 0.35))
    oi = N.new('ShaderNodeObjectInfo')
    em = N.new('ShaderNodeEmission'); L.new(oi.outputs['Color'], em.inputs[0])
    L.new(math_('MULTIPLY', math_('MULTIPLY', mask, oi.outputs['Alpha']), 3.0), em.inputs[1])
    face = N.new('ShaderNodeEmission'); face.inputs[0].default_value = INK; face.inputs[1].default_value = 1.0
    add = N.new('ShaderNodeAddShader')
    L.new(em.outputs[0], add.inputs[0]); L.new(face.outputs[0], add.inputs[1])
    L.new(add.outputs[0], out.inputs[0])
    return m

# ---------------------------------------------------------------------------
# primitives
# ---------------------------------------------------------------------------
_fonts = {}
def font(w):
    if w not in _fonts:
        _fonts[w] = bpy.data.fonts.load(os.path.join(FONT_DIR, f'Geologica-{w}.ttf'))
    return _fonts[w]

def link(o):
    bpy.context.scene.collection.objects.link(o)
    return o

def tracking(size):
    """apple-design: size-specific tracking — tighten display, open small text."""
    if size >= 1.4: return 0.94
    if size >= 0.8: return 0.97
    if size >= 0.5: return 1.0
    return 1.05

def text(body, size, loc, color=WHITE, weight=500, strength=1.2, align='CENTER',
         a=0.0, name=None):
    cu = bpy.data.curves.new(name or 'T', 'FONT')
    cu.body = body; cu.font = font(weight); cu.size = size
    cu.align_x = align; cu.align_y = 'CENTER'
    cu.space_character = tracking(size)
    o = link(bpy.data.objects.new(name or ('T_' + body[:12]), cu))
    o.location = loc; o.rotation_euler = (math.radians(90), 0, 0)
    o.data.materials.append(mat_em(color, strength, 'm_' + body[:10], a))
    return o

def line_words(body, size, cx, z, y=-0.6, color=WHITE, weight=500, strength=1.2):
    """A centred line built from per-word objects (for wave reveals)."""
    ws = body.split(' ')
    objs = [text(w, size, (0, y, z), color, weight, strength, align='LEFT') for w in ws]
    bpy.context.view_layer.update()
    widths = [o.dimensions.x for o in objs]
    space = size * 0.27
    total = sum(widths) + space * (len(ws) - 1)
    x = cx - total / 2
    for o, w in zip(objs, widths):
        o.location.x = x; x += w + space
    return objs

def reveal(objs, t, rise=None, gaps=(0.0, 0.07, 0.12, 0.155, 0.18, 0.2, 0.215), dur=0.5):
    """choreograph: non-uniform, shrinking gaps; enter from 92% + opacity, rise ~0.25em."""
    for i, o in enumerate(objs):
        d = gaps[min(i, len(gaps) - 1)] + max(0, i - len(gaps) + 1) * 0.015
        f0 = F(t + d); f1 = f0 + int(dur * FPS)
        r = rise if rise is not None else o.data.size * 0.28
        z = o.location.z
        alpha(o, f0, f1 - 3, 0.0, 1.0, EASE_OUT)
        seg(o, 'location', f0, f1, z - r, z, EASE_OUT, 2)
        for ax in range(3):
            seg(o, 'scale', f0, f1, 0.94, 1.0, EASE_OUT, ax)

def leave(objs, t, dur=0.28, lift=0.25):
    """Exits: everything at once, shorter than the entrance, accelerating away."""
    for o in objs:
        f0 = F(t); f1 = f0 + int(dur * FPS)
        z = o.location.z
        alpha(o, f0, f1, 1.0, 0.0, EASE_EXIT)
        seg(o, 'location', f0, f1, z, z + lift, EASE_EXIT, 2)

def fade_in(o, t, dur=0.45):
    alpha(o, F(t), F(t + dur), 0.0, 1.0, EASE_OUT)

def poly_curve(points_list, bevel=0.04, name='C'):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = bevel; cu.bevel_resolution = 2; cu.use_fill_caps = True
    cu.bevel_factor_mapping_start = 'SEGMENTS'; cu.bevel_factor_mapping_end = 'SEGMENTS'
    for pts in points_list:
        sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
        for p, c in zip(sp.points, pts):
            p.co = (c[0], c[1], c[2], 1)
    return link(bpy.data.objects.new(name, cu))

def draw_on(obj, f0, f1, curve=EASE_OUT, path='bevel_factor_end', v0=0.0, v1=1.0):
    if curve == 'linear':
        A.ease_move(obj.data, path, f0, f1, v0, v1, profile='linear')
    else:
        seg(obj.data, path, f0, f1, v0, v1, curve)

def circle_pts(r, n=160, a0=0.0, a1=2 * math.pi, y=0.0):
    return [(r * math.cos(a0 + (a1 - a0) * i / (n - 1)), y, r * math.sin(a0 + (a1 - a0) * i / (n - 1))) for i in range(n)]

def pill_pts(w, h, cx, cz, y, n=24):
    r = h / 2; pp = []
    for i in range(n + 1):
        a = math.pi / 2 + math.pi * i / n
        pp.append((cx - w / 2 + r + r * math.cos(a), y, cz + r * math.sin(a)))
    for i in range(n + 1):
        a = -math.pi / 2 + math.pi * i / n
        pp.append((cx + w / 2 - r + r * math.cos(a), y, cz + r * math.sin(a)))
    pp.append(pp[0])
    return pp

def rbox(sx, sz, depth, mat, name, bevel=0.08):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.active_object; o.name = name
    o.scale = (sx, depth, sz)
    bpy.ops.object.transform_apply(scale=True)
    md = o.modifiers.new('bev', 'BEVEL'); md.width = min(bevel, sx / 2.01, sz / 2.01, depth / 2.01) if depth > 0.03 else min(bevel, sx / 2.01, sz / 2.01); md.segments = 5
    md.affect = 'EDGES'
    o.data.materials.append(mat)
    for p in o.data.polygons: p.use_smooth = True
    return o

def rrect(sx, sz, mat, name, r=0.2, y=0.0, extrude=0.0, bevel=0.0):
    """Rounded rectangle (2D UI surface or, with extrude, a slab) from a filled curve."""
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '2D'; cu.fill_mode = 'BOTH'
    cu.extrude = extrude; cu.bevel_depth = bevel; cu.bevel_resolution = 3
    sp = cu.splines.new('POLY')
    pts = []
    n = 10
    for cx, cz, a0 in ((sx / 2 - r, sz / 2 - r, 0), (-sx / 2 + r, sz / 2 - r, 90), (-sx / 2 + r, -sz / 2 + r, 180), (sx / 2 - r, -sz / 2 + r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    sp.points.add(len(pts) - 1)
    for p, (x, z) in zip(sp.points, pts):
        p.co = (x, z, 0, 1)
    sp.use_cyclic_u = True
    o = link(bpy.data.objects.new(name, cu))
    o.rotation_euler = (math.radians(90), 0, 0); o.location.y = y
    o.data.materials.append(mat)
    return o

def empty(name, loc=(0, 0, 0)):
    e = link(bpy.data.objects.new(name, None)); e.location = loc; return e

def area_light(name, loc, rot, energy, color=(1, 1, 1), size=4.0):
    d = bpy.data.lights.new(name, 'AREA'); d.energy = energy; d.size = size; d.color = color[:3]
    o = link(bpy.data.objects.new(name, d)); o.location = loc; o.rotation_euler = rot
    return o

def station_lights(z):
    area_light('key', (-6, -8, z + 6), (math.radians(60), 0, math.radians(-35)), 900, (1, .96, .9), 6)
    area_light('rim', (5, 6, z + 4), (math.radians(-60), 0, math.radians(145)), 700, (.6, .9, 1), 5)

def trace(curve_obj, pts, f0, f1, head, interp='LINEAR'):
    """Draw a polyline at constant speed along its length; the head dot rides the tip."""
    import bisect
    curve_obj.data.bevel_factor_mapping_end = 'SPLINE'
    curve_obj.data.bevel_factor_mapping_start = 'SPLINE'
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    L = cum[-1]
    A.ease_move(curve_obj.data, 'bevel_factor_end', f0, f1, 0.0, 1.0, profile='linear')
    for f in range(f0, f1 + 1):
        u = (f - f0) / (f1 - f0); d = u * L
        i = min(max(bisect.bisect_left(cum, d) - 1, 0), len(pts) - 2)
        t = 0 if cum[i + 1] == cum[i] else (d - cum[i]) / (cum[i + 1] - cum[i])
        p = [pts[i][k] + (pts[i + 1][k] - pts[i][k]) * t for k in range(3)]
        for k in range(3):
            kv(head, 'location', f, p[k], k, 'LINEAR')
    return cum, L

def ecg(x, peaks, amp=1.0):
    y = 0.0
    for p in peaks:
        d = x - p
        y += 0.16 * math.exp(-((d + 0.42) / 0.07) ** 2)
        y += -0.22 * math.exp(-((d + 0.08) / 0.025) ** 2)
        y += 1.55 * math.exp(-((d) / 0.035) ** 2)
        y += -0.42 * math.exp(-((d - 0.08) / 0.03) ** 2)
        y += 0.30 * math.exp(-((d - 0.42) / 0.11) ** 2)
    return y * amp

# ===========================================================================
# BUILD
# ===========================================================================
def build():
    sc = reset()
    compositor(sc)
    card_mat = mat_card()
    beats = []
    handlers = {}

    # ------------------------------------------------------------- camera rig
    piv = empty('CAM_PIVOT')
    cd = bpy.data.cameras.new('CAM')
    cam = link(bpy.data.objects.new('CAM', cd))
    cam.parent = piv
    cam.rotation_euler = (math.radians(90), 0, 0)
    cd.lens = 40; cd.sensor_fit = 'HORIZONTAL'; cd.sensor_width = 36
    cd.clip_end = 400
    cd.dof.use_dof = True; cd.dof.aperture_fstop = 8.0
    focus = empty('CAM_FOCUS'); focus.parent = piv
    cd.dof.focus_object = focus
    sc.camera = cam

    cam_keys = {'z': [], 'rot': [], 'D': []}
    def camkey(s, z=None, rot=None, D=None, curve=EASE_SOFT):
        for k, v in (('z', z), ('rot', rot), ('D', D)):
            if v is not None:
                cam_keys[k].append((s, v, curve))

    # ------------------------------------------------------------- ambient: far dust (parallax depth)
    dust_me = bpy.data.meshes.new('dust')
    bpy.ops.mesh.primitive_ico_sphere_add(radius=0.035, subdivisions=1)
    dsrc = bpy.context.active_object; dust_me = dsrc.data
    dm = mat_em(GREY, 0.6, 'dust', 1.0); dust_me.materials.append(dm)
    bpy.data.objects.remove(dsrc)
    for i in range(520):
        o = link(bpy.data.objects.new(f'dust{i}', dust_me))
        o.location = (random.uniform(-16, 16), random.uniform(18, 40), random.uniform(-330, 25))
        s = random.uniform(0.6, 1.8); o.scale = (s, s, s)

    # ======================================================= S1 HOOK 0–6 s
    z0 = 0.0
    peaks = [-3.2, 0.2, 3.6]
    xs = [-6.0 + 12.0 * i / 899 for i in range(900)]
    pts1 = [(x, -0.2, z0 + ecg(x, peaks)) for x in xs]
    line = poly_curve([pts1], bevel=0.035, name='ECG')
    lm = mat_em(CORAL, 4.0, 'ecg', 1.0); line.data.materials.append(lm)
    t0, t1 = 0.4, 5.6
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.09, segments=24, ring_count=12)
    head = bpy.context.active_object; head.name = 'ECG_HEAD'
    hm = mat_em(WHITE, 12.0, 'head', 1.0); head.data.materials.append(hm)
    cum1, L1 = trace(line, pts1, F(t0), F(t1), head)
    A.ease_move(line.data, 'bevel_factor_start', F(t0 + 1.6), F(t1 + 1.6), 0.0, 1.0, profile='linear')
    peak_t = []
    for p in peaks:
        ip = min(range(len(xs)), key=lambda i: abs(xs[i] - p))
        ts = t0 + cum1[ip] / L1 * (t1 - t0); peak_t.append(ts)
        beats.append((ts, 'heart'))
        strength_key(lm, F(ts) - 2, 4.0); strength_key(lm, F(ts), 14.0); strength_key(lm, F(ts) + 8, 4.0)
    alpha(lm, F(5.7), F(6.3), 1.0, 0.0, EASE_EXIT)
    for ax in range(3):
        seg(head, 'scale', F(5.55), F(5.95), 1.0, 4.0, EASE_IO, ax)
    alpha(hm, F(5.8), F(6.2), 1.0, 0.0, EASE_EXIT)

    # heading: "7 днів" lead, "до Кроку" support (heading + continuation, no eyebrow)
    h1 = line_words('7 днів', 2.3, 0, z0 + 4.6, color=WHITE, weight=700)
    h2 = line_words('до Кроку', 0.95, 0, z0 + 2.75, color=GREY, weight=300)
    reveal(h1, peak_t[0] + 0.02)          # lands with the first heartbeat
    reveal(h2, peak_t[0] + 0.22)
    sub = line_words('а в голові — хаос', 0.56, 0, z0 - 4.3, color=GREY, weight=300)
    reveal(sub, peak_t[2] + 0.02)         # with the last beat, right before the burst
    leave(h1 + h2 + sub, 5.55)

    camkey(0.0, z=0, rot=0, D=15.0)
    camkey(5.8, D=12.6, curve=EASE_SOFT)

    # ======================================================= S2 CHAOS 6–14 s
    burst_t = 6.0; beats.append((burst_t, 'burst'))
    head_world = Vector((6.0, -0.2, z0))
    PIV_LOC = Vector((0, 4.0, z0))
    n_cards = 420
    pivots = [empty(f'VORTEX_{k}', PIV_LOC) for k in range(6)]
    order_t, pull_t = 15.0, 13.4
    piv_angle = {}
    for k, p in enumerate(pivots):
        w = (0.55 + 0.18 * k) * (1 if k % 2 == 0 else -1)
        a_pull = w * (pull_t - burst_t); a_end = a_pull + w * 0.6
        kv(p, 'rotation_euler', F(burst_t), 0.0, 2, 'LINEAR')
        kv(p, 'rotation_euler', F(pull_t), a_pull, 2, 'LINEAR')
        kv(p, 'rotation_euler', F(order_t), a_end, 2, 'QUAD', 'EASE_OUT')
        piv_angle[k] = a_end

    def to_local(world, ang):
        return Matrix.Rotation(-ang, 4, 'Z') @ (Vector(world) - PIV_LOC)

    ring_targets = []
    for r, n in ((3.1, 22), (4.1, 30), (5.1, 38)):
        for i in range(n):
            a = 2 * math.pi * i / n + r
            ring_targets.append(((r * math.cos(a), 1.0, z0 + 0.6 + r * math.sin(a)), 0.42, True))
    wall = []
    for j in range(24):
        for i in range(14):
            wall.append(((-11.05 + i * 1.7, 16.0, z0 + 0.6 - 20.7 + j * 1.8), 1.0, False))
    random.shuffle(wall)
    targets = ring_targets + wall[: n_cards - len(ring_targets)]

    plane_me = bpy.data.meshes.new('cardmesh')
    w2, h2 = 0.45, 0.62
    plane_me.from_pydata([(-w2, 0, -h2), (w2, 0, -h2), (w2, 0, h2), (-w2, 0, h2)], [], [(0, 1, 2, 3)])
    uv = plane_me.uv_layers.new()
    for li, c in zip(range(4), [(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[li].uv = c
    plane_me.materials.append(card_mat)
    palette = [MINT, SKY, PAPER, CORAL, AMBER]
    for i in range(n_cards):
        k = i % len(pivots); p = pivots[k]
        o = link(bpy.data.objects.new(f'card{i}', plane_me)); o.parent = p
        col = random.choices(palette, weights=[5, 2, 2, 1, 1])[0]
        r = random.uniform(2.0, 5.6); th = random.uniform(0, 2 * math.pi)
        chaos = Vector((r * math.cos(th), r * math.sin(th), random.uniform(-10.5, 10.5)))
        rot0 = Vector((random.uniform(0, 6.3), random.uniform(0, 6.3), random.uniform(0, 6.3)))
        start = to_local(head_world, 0.0)
        fb = F(burst_t) + [0, 1, 1, 2, 2, 3, 3, 4, 5][i % 9]
        fa = fb + 22 + random.randint(0, 10)
        for ax in range(3):
            seg(o, 'location', fb, fa, start[ax], chaos[ax], EASE_OUT, ax)
            seg(o, 'scale', fb, fa, 0.6, 1.0, EASE_OUT, ax)
        fp = F(pull_t) + random.randint(0, 12)
        drift = chaos + Vector((0, 0, random.uniform(-1.2, 1.2)))
        spin = Vector((random.uniform(-3, 3), random.uniform(-3, 3), random.uniform(-3, 3)))
        tgt, scl, in_ring = targets[i]
        a_end = piv_angle[k]
        loc_t = to_local(tgt, a_end)
        fo = F(order_t) + random.randint(-6, 10)
        for ax in range(3):
            seg(o, 'location', fa, fp, chaos[ax], drift[ax], EASE_SOFT, ax)
            seg(o, 'location', fp, fo, drift[ax], loc_t[ax], EASE_IO, ax)
            seg(o, 'rotation_euler', fb, fp, rot0[ax], rot0[ax] + spin[ax], EASE_SOFT, ax)
            seg(o, 'rotation_euler', fp, fo, rot0[ax] + spin[ax], (0, 0, -a_end)[ax], EASE_IO, ax)
            seg(o, 'scale', fp, fo, 1.0, scl, EASE_IO, ax)
        A.key_vector(o, 'color', fb, col[:3]); kv(o, 'color', fb - 1, 0.0, 3, 'CONSTANT'); kv(o, 'color', fb, 0.55, 3); kv(o, 'color', fp, 0.55, 3)
        if True:
            o.hide_render = True
            o.keyframe_insert('hide_render', frame=fb - 2); o.hide_render = False; o.keyframe_insert('hide_render', frame=fb - 1)
        if in_ring:
            A.key_vector(o, 'color', fo, MINT[:3]); kv(o, 'color', fo, 1.3, 3); kv(o, 'color', fo + 30, 0.85, 3)
        else:
            A.key_vector(o, 'color', fo, col[:3]); kv(o, 'color', fo, 0.08, 3)
    beats.append((pull_t, 'riser_end'))

    # scrim (Apple: dim to focus) + one-line fact, then the question
    scrim = rrect(9.2, 6.2, mat_em(BG, 1.0, 'scrim', 0.0), 'SCRIM', r=0.6, y=-4.4)
    scrim.location.z = z0 - 0.2
    scrim.scale = (0.64, 0.64, 0.64)
    alpha(scrim, F(6.9), F(7.4), 0.0, 0.95, EASE_OUT); alpha(scrim, F(13.0), F(13.4), 0.95, 0.0, EASE_EXIT)
    S = 0.64     # objects at y=-5 sit closer: scale to keep sizes in screen units
    # counter "90 000+ питань" — number grows, block stays centred on its final width
    cnt = text('90 000+', 1.2, (0, -5.0, z0 + 1.0), WHITE, 700, 1.5, align='RIGHT', name='COUNTER')
    lbl = text('питань', 1.2, (0, -5.0, z0 + 1.0), GREY, 300, 1.2, align='LEFT')
    for o in (cnt, lbl): o.scale = (S, S, S)
    bpy.context.view_layer.update()
    wc, wl = cnt.dimensions.x, lbl.dimensions.x
    gap = 1.2 * 0.3 * S
    x0 = -(wc + gap + wl) / 2
    cnt.location.x = x0 + wc; lbl.location.x = x0 + wc + gap   # number grows leftwards, label stays
    sc['counter'] = (F(7.0), F(9.2), 90000)
    for o, t in ((cnt, 7.0), (lbl, 7.12)):
        alpha(o, F(t), F(t + 0.45), 0.0, 1.0, EASE_OUT)
        seg(o, 'location', F(t), F(t + 0.5), z0 + 1.0 - 0.3, z0 + 1.0, EASE_OUT, 2)
    for s in (7.0, 7.4, 7.8, 8.15, 8.5, 8.8, 9.05, 9.2):
        beats.append((s, 'tick'))
    q = line_words('Як це все вивчити?', 0.9 * S, 0, z0 - 1.25, y=-5.0, color=WHITE, weight=500)
    reveal(q, 10.4, rise=0.15); beats.append((10.4, 'pop'))
    leave([cnt, lbl] + q, 12.95, lift=0.15)
    beats.append((11.8, 'riser'))

    camkey(7.5, D=13.4, rot=0, curve=EASE_OUT)
    camkey(13.4, rot=-7, curve=EASE_SOFT)

    # ======================================================= S3 LOGO 14–20 s
    def make_logo(cz, t_start, big=1.0, name='LOGO'):
        R = 1.65 * big
        ring = poly_curve([circle_pts(R, 200, math.pi / 2, math.pi / 2 + 2 * math.pi, y=-0.3)],
                          bevel=0.07 * big, name=name + '_ring')
        ring.location.z = cz + 0.6 * big
        rm = mat_em(MINT, 3.0, name + 'ring', 1.0); ring.data.materials.append(rm)
        draw_on(ring, F(t_start), F(t_start + 0.8), EASE_IO)
        xs2 = [-2.4 * big + 4.8 * big * i / 399 for i in range(400)]
        pl = poly_curve([[(x, -0.35, cz + 0.6 * big + ecg(x / big, [0.15], 0.75) * big) for x in xs2]],
                        bevel=0.06 * big, name=name + '_pulse')
        pm = mat_em(WHITE, 3.5, name + 'pulse', 1.0); pl.data.materials.append(pm)
        draw_on(pl, F(t_start + 0.55), F(t_start + 1.3), EASE_IO)
        hit = t_start + 1.3
        for m, base in ((rm, 3.0), (pm, 3.5)):
            strength_key(m, F(hit) - 1, base); strength_key(m, F(hit) + 1, 16.0); strength_key(m, F(hit) + 14, base)
        for ax in (0, 2):
            seg(ring, 'scale', F(hit), F(hit) + 4, 1.0, 1.06, EASE_OUT, ax)
            seg(ring, 'scale', F(hit) + 4, F(hit) + 16, 1.06, 1.0, EASE_IO, ax)
        return ring, pl, hit

    ring, pulse, hit = make_logo(z0, 14.3)
    beats.append((hit, 'impact'))
    plate2 = rrect(8.6, 2.9, mat_em(BG, 1.0, 'plate2', 0.0), 'PLATE2', r=0.5, y=0.3)
    plate2.location.z = z0 - 3.15
    alpha(plate2, F(hit), F(hit + 0.3), 0.0, 0.96, EASE_OUT)
    wm = line_words('Doctrina', 1.6, 0, z0 - 2.75, y=-0.4, color=WHITE, weight=600)
    tg = line_words('тести Крок з поясненнями', 0.5, 0, z0 - 3.95, y=-0.4, color=MINT, weight=500, strength=1.6)
    reveal(wm, hit + 0.05); reveal(tg, hit + 0.3)
    leave(wm + tg, 19.3)

    def hud(cz, R, t_in, name, big=1.0):
        specs = [(R * 1.32, 0.012, [(0.1, 1.2), (1.5, 2.9), (3.3, 5.6)], 7, MINT, 0.9),
                 (R * 1.55, 0.008, [(i * 0.35, i * 0.35 + 0.18) for i in range(18)], -4, WHITE, 0.5)]
        for j, (rr, bv, segs, deg, colr, st) in enumerate(specs):
            o = poly_curve([circle_pts(rr, 40, a, b, y=0.2) for a, b in segs], bevel=bv * big * 2, name=f'{name}_hud{j}')
            o.location.z = cz + 0.6 * big
            mm = mat_em(colr, st * 2, f'{name}hud{j}', 0.0); o.data.materials.append(mm)
            alpha(mm, F(t_in + j * 0.12), F(t_in + 0.6 + j * 0.12), 0.0, 1.0, EASE_OUT)
            for ax in (0, 2):
                seg(o, 'scale', F(t_in + j * 0.12), F(t_in + 0.8 + j * 0.12), 0.94, 1.0, EASE_OUT, ax)
            kv(o, 'rotation_euler', F(t_in), 0.0, 1, 'LINEAR')
            kv(o, 'rotation_euler', F(t_in + 6), math.radians(deg), 1, 'LINEAR')
        for d in range(3):
            a = 0.6 + d * 2.1
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07 * big, segments=16, ring_count=8)
            s = bpy.context.active_object
            s.location = (R * 1.32 * math.cos(a), 0.2, cz + 0.6 * big + R * 1.32 * math.sin(a))
            mm = mat_em(WHITE, 6, f'{name}dot{d}', 0.0); s.data.materials.append(mm)
            alpha(mm, F(t_in + 0.3 + [0, 0.07, 0.12][d]), F(t_in + 0.6 + [0, 0.07, 0.12][d]), 0, 1, EASE_OUT)
    hud(z0, 1.65, hit + 0.15, 'H1')
    station_lights(z0)

    camkey(14.6, D=13.4)
    camkey(17.2, rot=3, D=11.6, curve=EASE_OUT)

    # ======================================================= FEATURES
    def feature_title(cz, title, sub, t_in, t_out, sub_color=MINT):
        a = line_words(title, 0.92, 0, cz + 6.6, color=WHITE, weight=600)
        b = line_words(sub, 0.5, 0, cz + 5.6, color=sub_color, weight=400 if False else 500)
        reveal(a, t_in); reveal(b, t_in + 0.2)
        leave(a + b, t_out)
        return a + b

    def caption(cz, body, t_in, t_out, z=-6.2, color=GREY, size=0.44, weight=300):
        c = line_words(body, size, 0, cz + z, color=color, weight=weight)
        reveal(c, t_in, rise=0.12, dur=0.45)
        leave(c, t_out)
        return c

    # ---------------------------------------------------- F1 booklets 20–26
    z1 = SZ(1); T1 = 20.2
    station_lights(z1)
    feature_title(z1, 'Буклети всіх років', 'Крок 1 · 2 · 3 · М · Б', T1 + 0.25, 25.4)
    labels = ['1', '2', '3', 'М', 'Б']
    cols5 = [MINT, SKY, PAPER, CORAL, AMBER]
    drop_land = []
    for i, (lab, colr) in enumerate(zip(labels, cols5)):
        x = -3.6 + i * 1.8
        grp = empty(f'BK{i}', (x, 0, z1 + 0.3))
        fd = F(T1 + 0.55) + [0, 3, 5, 7, 8][i]       # shrinking gaps
        # drop: real gravity timing, then a small damped settle (momentum earned → slight bounce)
        A.key_ballistic(grp, 'location', fd, 9.0, ground=z1 + 0.3, index=2)
        fl = fd + A.fall_frames(9.0)
        seg(grp, 'location', fl, fl + 5, z1 + 0.3, z1 + 0.48, EASE_OUT, 2)
        seg(grp, 'location', fl + 5, fl + 12, z1 + 0.48, z1 + 0.3, EASE_IO, 2)
        drop_land.append((fl - 1) / FPS)
        beats.append(((fl - 1) / FPS, 'thud'))
        for j in range(7):
            pg = rbox(1.56, 2.3, 0.05, mat_surface(hexc('EAE6DD'), 0.6, name=f'pg{i}{j}', coat=0.0), f'page{i}_{j}', bevel=0.02)
            pg.parent = grp; pg.location = (0, 0.06 + j * 0.055, 0)
            fe = F(22.5) + [0, 2, 4, 5, 6][i] + [0, 1, 2, 3, 4, 4, 5][j]
            for ax, (v0, v1) in enumerate(((0, 0.05 * j), (0.06 + j * 0.055, 0.6 + j * 0.62), (0, 0.22 * j))):
                seg(pg, 'location', fe, fe + 20, v0, v1, EASE_OUT, ax)
            seg(pg, 'rotation_euler', fe, fe + 20, 0, math.radians(-4 * j), EASE_OUT, 0)
            seg(pg, 'rotation_euler', fe, fe + 20, 0, math.radians(2 * j), EASE_OUT, 1)
        cov = rbox(1.64, 2.4, 0.08, mat_surface(colr, 0.3, name=f'cov{i}', em=colr, em_str=0.5), f'cover{i}', bevel=0.04)
        cov.parent = grp
        lt = text(lab, 1.15, (0, -0.06, 0.25), INK, 700, 1.0, a=1.0); lt.parent = grp; lt.location = (0, -0.06, 0.25)
        kt = text('КРОК', 0.24, (0, -0.06, -0.78), INK, 600, 1.0, a=1.0); kt.parent = grp; kt.location = (0, -0.06, -0.78)
    beats.append((22.5, 'whoosh_soft'))
    caption(z1, '490 буклетів · 90 000+ питань', 23.3, 25.4, z=-4.7, color=WHITE, size=0.52, weight=500)

    # ---------------------------------------------------- F2 explanation 26–32
    z2 = SZ(2); T2 = 26.2
    station_lights(z2)
    feature_title(z2, 'Пояснення', 'до кожного питання', T2 + 0.25, 31.4)
    cardp = empty('QCARD', (0, 0, z2 - 0.2))
    body = rrect(6.6, 8.4, mat_surface(hexc('121923'), 0.65, name='qbody', coat=0.0), 'QBODY', r=0.45, extrude=0.06, bevel=0.02)
    body.parent = cardp; body.location = (0, 0, 0)
    qm = text('?', 4.2, (0, -0.1, 0.9), MINT, 700, 2.4, a=1.0); qm.parent = cardp; qm.location = (0, -0.1, 0.9)
    for k in range(3):
        bar = rbox(4.6 - k * 0.9, 0.18, 0.02, mat_em(DIM, 1.0, f'fbar{k}', 1.0), f'fbar{k}', bevel=0.08)
        bar.parent = cardp; bar.location = (0, -0.1, -2.0 - k * 0.55)
    back = empty('QBACK'); back.parent = cardp; back.rotation_euler = (0, 0, math.pi)
    opts = ['A', 'B', 'C', 'D', 'E']; correct = 2
    flip_t = 27.0; settle_t = flip_t + 0.62
    for k, L_ in enumerate(opts):
        zz = 2.9 - k * 0.95
        row = rrect(5.4, 0.72, mat_em(hexc('1A2330'), 1.0, f'row{k}', 1.0), f'row{k}', r=0.2)
        row.parent = back; row.location = (0, -0.09, zz)
        lt = text(L_, 0.38, (-2.3, -0.14, zz), WHITE, 600, 1.2, a=1.0); lt.parent = back; lt.location = (-2.3, -0.14, zz)
        bar = rbox(2.8 - (k % 3) * 0.5, 0.12, 0.01, mat_em(GREY, 0.9, f'obar{k}', 1.0), f'obar{k}', bevel=0.05)
        bar.parent = back; bar.location = (-0.4 - (k % 3) * 0.25, -0.14, zz)
        if k == correct:
            hl = rrect(5.5, 0.8, mat_em(MINT, 1.0, 'hl', 0.0), 'HL', r=0.24)
            hl.parent = back; hl.location = (0, -0.095, zz)
            alpha(hl, F(settle_t + 0.25), F(settle_t + 0.45), 0.0, 0.38, EASE_OUT)
            ck = poly_curve([[(1.95, -0.2, zz - 0.02), (2.12, -0.2, zz - 0.2), (2.45, -0.2, zz + 0.2)]], 0.05, 'CHECK')
            ck.parent = back
            ck.data.materials.append(mat_em(WHITE, 5.0, 'ck', 1.0))
            draw_on(ck, F(settle_t + 0.3), F(settle_t + 0.55), EASE_OUT)
    beats.append((settle_t + 0.3, 'ding'))
    exl = text('Пояснення', 0.36, (-2.65, -0.14, -2.0), MINT, 600, 1.8, align='LEFT', a=0.0)
    exl.parent = back; exl.location = (-2.65, -0.14, -2.0)
    alpha(exl, F(settle_t + 0.75), F(settle_t + 1.05), 0.0, 1.0, EASE_OUT)
    for k in range(4):
        wbar = [5.2, 4.8, 5.0, 3.1][k]
        b = rbox(wbar, 0.13, 0.01, mat_em(WHITE, 0.8, f'ebar{k}', 1.0), f'ebar{k}', bevel=0.05)
        b.parent = back
        fe = F(settle_t + 0.95) + [0, 3, 5, 6][k]
        seg(b, 'scale', fe, fe + 10, 0.0001, 1.0, EASE_OUT, 0)        # clip-path style wipe from the left
        seg(b, 'location', fe, fe + 10, -2.65, -2.65 + wbar / 2, EASE_OUT, 0)
        b.location = (-2.65, -0.14, -2.6 - k * 0.42)
    # flip: anticipation (small dip) → turn → slight settle; the lift is the secondary motion
    seg(cardp, 'rotation_euler', F(flip_t - 0.15), F(flip_t), 0.0, math.radians(-6), EASE_OUT, 2)
    seg(cardp, 'rotation_euler', F(flip_t), F(settle_t), math.radians(-6), math.pi + math.radians(3), EASE_IO, 2)
    seg(cardp, 'rotation_euler', F(settle_t), F(settle_t + 0.3), math.pi + math.radians(3), math.pi, EASE_OUT, 2)
    seg(cardp, 'location', F(flip_t), F(flip_t + 0.3), z2 - 0.2, z2 + 0.25, EASE_OUT, 2)
    seg(cardp, 'location', F(flip_t + 0.3), F(settle_t + 0.2), z2 + 0.25, z2 - 0.2, EASE_IO, 2)
    beats.append((flip_t, 'flip'))
    caption(z2, 'розбір, а не лише правильна відповідь', 29.4, 31.4, z=-5.6, color=WHITE, size=0.44, weight=400)

    # ---------------------------------------------------- F3 spaced repetition 32–38
    z3 = SZ(3); T3 = 32.2
    station_lights(z3)
    feature_title(z3, 'Інтервальне', 'повторення', T3 + 0.25, 37.4)
    gx0, gx1, gz0, gz1 = -4.4, 4.4, z3 - 3.0, z3 + 3.2
    axes = poly_curve([[(gx0, 0, gz1), (gx0, 0, gz0), (gx1, 0, gz0)]], 0.02, 'AXES')
    am = mat_em(DIM, 1.2, 'axes', 1.0); axes.data.materials.append(am)
    draw_on(axes, F(T3 + 0.3), F(T3 + 0.9), EASE_IO)
    al = text('пам’ять', 0.3, (gx0 + 0.15, -0.1, gz1 + 0.35), GREY, 400, align='LEFT'); fade_in(al, T3 + 0.7)
    al2 = text('час', 0.3, (gx1, -0.1, gz0 - 0.4), GREY, 400, align='RIGHT'); fade_in(al2, T3 + 0.8)
    reviews = [0.0, 1.2, 3.0, 5.6]
    def X(u): return gx0 + (gx1 - gx0) * u / 8.4
    def Zr(r): return gz0 + (gz1 - gz0 - 0.4) * r
    nr = [(X(u), -0.05, Zr(math.exp(-u / 1.2) * 0.92 + 0.04)) for u in [8.0 * i / 199 for i in range(200)]]
    ncur = poly_curve([nr], 0.03, 'NOREV'); ncur.data.materials.append(mat_em(CORAL, 2.2, 'norev', 1.0))
    draw_on(ncur, F(33.0), F(34.2), EASE_OUT)
    nlab = text('без повторення', 0.3, (X(5.6), -0.1, Zr(0.14) + 0.35), CORAL, 400); fade_in(nlab, 34.0)
    stab = [1.0, 2.2, 4.5, 9.0]
    pts3 = []
    for i in range(400):
        u = 8.0 * i / 399
        k = max(j for j, rv in enumerate(reviews) if rv <= u)
        pts3.append((X(u), -0.1, Zr(math.exp(-(u - reviews[k]) / stab[k]) * 0.92 + 0.04)))
    rcur = poly_curve([pts3], 0.05, 'REV'); rcur.data.materials.append(mat_em(MINT, 3.0, 'rev', 1.0))
    draw_on(rcur, F(34.6), F(36.6), 'linear')       # constant motion = linear (it's a progress trace)
    for j, rv in enumerate(reviews[1:]):
        t = 34.6 + rv / 8.0 * 2.0
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.13, segments=16, ring_count=8)
        d = bpy.context.active_object
        d.location = (X(rv), -0.15, Zr(0.96))
        dmm = mat_em(WHITE, 8, f'rdot{j}', 0.0); d.data.materials.append(dmm)
        alpha(dmm, F(t) - 1, F(t) + 3, 0.0, 1.0, EASE_OUT)
        for ax in range(3):
            seg(d, 'scale', F(t) - 1, F(t) + 6, 0.6, 1.0, EASE_OUT, ax)
        pr = poly_curve([circle_pts(0.3, 48, y=-0.15)], 0.015, f'ping{j}')
        pr.location = d.location.copy(); pr.location.y = 0
        prm = mat_em(MINT, 4, f'pingm{j}', 0.0); pr.data.materials.append(prm)
        for ax in (0, 2):
            seg(pr, 'scale', F(t), F(t) + 14, 0.5, 3.0, EASE_OUT, ax)
        alpha(prm, F(t) - 1, F(t), 0.0, 1.0, EASE_OUT)
        alpha(prm, F(t) + 2, F(t) + 14, 1.0, 0.0, EASE_OUT)
        beats.append((t, 'ping'))
        lb = text(f'повтор {j + 1}', 0.26, (X(rv), -0.1, gz0 - 0.4), WHITE, 400); fade_in(lb, t + 0.05)
    caption(z3, 'картка повертається саме тоді,', 36.3, 37.4, z=-4.9, color=WHITE, size=0.44, weight=400)
    caption(z3, 'коли ти починаєш її забувати', 36.42, 37.4, z=-5.55, color=WHITE, size=0.44, weight=400)

    # ---------------------------------------------------- F4 exam mode 38–44 (the product's own UI, one app frame)
    z4 = SZ(4); T4 = 38.2
    station_lights(z4)
    feature_title(z4, 'Режим іспиту', 'як на справжньому Кроці', T4 + 0.25, 43.4)
    PW, PH, PZ = 5.0, 9.9, z4 - 0.75
    phone = rrect(PW + 0.26, PH + 0.26, mat_surface(hexc('1A1F27'), 0.25, name='phone', coat=0.6), 'PHONE', r=0.66, y=0.30, extrude=0.12, bevel=0.03)
    phone.location.z = PZ
    screen = rrect(PW, PH, mat_em(hexc('0A0E13'), 1.0, 'screen', 1.0), 'SCREEN', r=0.5, y=0.08)
    screen.location.z = PZ
    island = rrect(1.3, 0.34, mat_em(hexc('000000'), 1.0, 'island', 1.0), 'ISLAND', r=0.17, y=0.06)
    island.location.z = PZ + PH / 2 - 0.42
    # phone arrives as one object; its content is already there (one entrance per container)
    for ax, (v0, v1) in ((2, (PZ - 1.2, PZ)),):
        for o in (phone, screen, island):
            seg(o, 'location', F(T4 + 0.35), F(T4 + 1.0), o.location.z - 1.2, o.location.z, EASE_OUT, 2)
    ui = []
    def ui_text(body, size, x, z, color=WHITE, weight=500, align='LEFT', name=None):
        o = text(body, size, (x, 0.0, PZ + z), color, weight, 1.3, align=align, a=0.0, name=name)
        ui.append(o); return o
    ui_text('Крок 1 · Іспит', 0.26, -PW / 2 + 0.45, PH / 2 - 1.05, GREY, 400)
    tmr = ui_text('02:41:07', 0.5, -PW / 2 + 0.45, PH / 2 - 1.62, WHITE, 600, name='TIMER')
    qn = ui_text('Питання 1', 0.3, PW / 2 - 0.45, PH / 2 - 1.6, MINT, 500, align='RIGHT', name='QNUM')
    n_cols, n_rows, pitch, ts = 8, 11, 0.5, 0.19
    tile_me = bpy.data.meshes.new('tile')
    tile_me.from_pydata([(-ts, 0, -ts), (ts, 0, -ts), (ts, 0, ts), (-ts, 0, ts)], [], [(0, 1, 2, 3)])
    base_me = tile_me.copy(); base_me.materials.append(mat_em(hexc('1C2430'), 1.0, 'tile_empty', 1.0))
    m_ok = mat_em(MINT, 2.2, 'tile_ok', 1.0); m_bad = mat_em(CORAL, 2.2, 'tile_bad', 1.0)
    ok_me = tile_me.copy(); ok_me.materials.append(m_ok)
    bad_me = tile_me.copy(); bad_me.materials.append(m_bad)
    gz_top = PZ + PH / 2 - 2.45
    n_tiles = n_cols * n_rows
    f_fill0, f_fill1 = F(T4 + 1.3), F(42.7)
    for idx in range(n_tiles):
        i, j = idx % n_cols, idx // n_cols
        x = -pitch * (n_cols - 1) / 2 + i * pitch
        zz = gz_top - j * pitch
        base = link(bpy.data.objects.new(f'tb{idx}', base_me)); base.location = (x, 0.03, zz)
        top = link(bpy.data.objects.new(f'tt{idx}', ok_me if random.random() > 0.13 else bad_me))
        top.location = (x, 0.0, zz)
        fs = f_fill0 + int(idx * (f_fill1 - f_fill0) / n_tiles)
        for ax in range(3):
            seg(top, 'scale', fs - 1, fs, 0.0001, 0.85, EASE_OUT, ax)
            seg(top, 'scale', fs, fs + 5, 0.85, 1.0, EASE_OUT, ax)
    sc['qnum'] = (f_fill0, f_fill1, n_tiles)
    sc['timer'] = (F(T4), 2 * 3600 + 41 * 60 + 7)
    btn = poly_curve([pill_pts(PW - 0.9, 0.7, 0, PZ - PH / 2 + 0.75, -0.02)], 0.02, 'BTN')
    bm = mat_em(MINT, 2.0, 'btn', 0.0); btn.data.materials.append(bm)
    ui_text('Завершити', 0.3, 0, -PH / 2 + 0.75, MINT, 500, align='CENTER')
    for k, o in enumerate(ui):
        fade_in(o, T4 + 0.75 + [0, 0.05, 0.08, 0.1][min(k, 3)], 0.4)
    alpha(bm, F(T4 + 0.85), F(T4 + 1.25), 0.0, 1.0, EASE_OUT)
    for t in [T4 + 1.3 + k * 0.16 for k in range(int((42.7 - T4 - 1.3) / 0.16))]:
        beats.append((t, 'tile'))
    caption(z4, 'таймер, бали, розбір помилок', 41.4, 43.4, z=-6.55, color=WHITE, size=0.44, weight=400)

    # ======================================================= S5 BUILD + S6 HERO 44–60
    z5 = SZ(5)
    peaks5 = [-3.6, -1.8, 0.0, 1.8, 3.6]
    xs5 = [-5.6 + 11.2 * i / 1199 for i in range(1200)]
    def base5(x):
        u = (x + 5.6) / 11.2
        return -6.0 + 6.6 * (u ** 1.35)
    pts5 = [(x, -0.3, z5 + base5(x) + ecg(x, peaks5, 0.8)) for x in xs5]
    line5 = poly_curve([pts5], 0.045, 'ECG5')
    l5m = mat_em(MINT, 4.0, 'ecg5', 1.0); line5.data.materials.append(l5m)
    t5a, t5b = 44.5, 51.2
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11, segments=24, ring_count=12)
    head5 = bpy.context.active_object; h5m = mat_em(WHITE, 12, 'head5', 1.0); head5.data.materials.append(h5m)
    cum5, L5 = trace(line5, pts5, F(t5a), F(t5b), head5)
    p5t = []
    for p in peaks5:
        ip = min(range(len(xs5)), key=lambda i: abs(xs5[i] - p))
        ts = t5a + cum5[ip] / L5 * (t5b - t5a); p5t.append(ts); beats.append((ts, 'heart2'))
        strength_key(l5m, F(ts) - 2, 4.0); strength_key(l5m, F(ts), 10.0); strength_key(l5m, F(ts) + 8, 4.0)
    alpha(h5m, F(t5b), F(t5b) + 6, 1.0, 0.0, EASE_EXIT)
    alpha(l5m, F(51.6), F(52.2), 1.0, 0.0, EASE_EXIT)
    w1 = line_words('Не зубри.', 1.05, 0, z5 + 6.4, color=WHITE, weight=600)
    w2 = line_words('Розумій.', 1.05, 0, z5 + 5.1, color=WHITE, weight=600)
    w3 = line_words('Пам’ятай.', 1.05, 0, z5 + 3.8, color=MINT, weight=600, strength=2.0)
    reveal(w1, p5t[1]); reveal(w2, p5t[2]); reveal(w3, p5t[3])   # each lands on a heartbeat
    leave(w1 + w2 + w3, 51.25)
    beats.append((49.9, 'riser'))

    zr = z5 + 1.4
    ring2, pulse2, hit2 = make_logo(zr, 51.0, big=1.15, name='LOGO2')
    beats.append((hit2, 'final'))
    hud(zr, 1.65 * 1.15, hit2 + 0.15, 'H2', big=1.15)
    wm2 = line_words('Doctrina', 1.75, 0, zr - 3.2, y=-0.4, color=WHITE, weight=600)
    tg2 = line_words('тести Крок 1, 2, 3, М, Б з поясненнями', 0.44, 0, zr - 4.45, y=-0.4, color=GREY, weight=400)
    reveal(wm2, hit2 + 0.05); reveal(tg2, hit2 + 0.3, gaps=(0, 0.04, 0.07, 0.09, 0.105, 0.115, 0.12))
    cz_ = zr - 6.35
    pl_ = poly_curve([pill_pts(5.6, 1.1, 0, cz_, -0.3)], 0.03, 'PILL'); plm = mat_em(MINT, 3.0, 'pill', 1.0)
    pl_.data.materials.append(plm)
    draw_on(pl_, F(hit2 + 0.9), F(hit2 + 1.6), EASE_IO)
    url = line_words('doctrina.space', 0.58, 0, cz_, y=-0.4, color=WHITE, weight=500, strength=1.5)
    reveal(url, hit2 + 1.35, rise=0.1)
    beats.append((hit2 + 1.35, 'pop'))
    station_lights(z5)

    # ------------------------------------------------------- camera: holds, drifts and whips
    camkey(19.55, z=z0, rot=3.5, D=11.4)
    def whip(t0, t1, z_to, D_to, rot_to=0.0):
        camkey(t1, z=z_to, rot=rot_to, D=D_to, curve=EASE_IO)
        beats.append((t0, 'whoosh'))
    whip(19.55, 20.2, z1, 12.2)
    camkey(22.4, z=z1, rot=0, D=12.2)
    camkey(25.55, z=z1, rot=7, D=11.6)
    whip(25.55, 26.2, z2, 12.4)
    camkey(31.55, z=z2, rot=0, D=10.8)
    whip(31.55, 32.2, z3, 12.0)
    camkey(37.55, z=z3, rot=-4, D=11.6)
    whip(37.55, 38.2, z4, 12.4)
    camkey(43.55, z=z4, rot=4, D=11.6)
    whip(43.55, 44.3, z5, 13.2)
    camkey(51.0, D=12.4)
    camkey(53.0, D=11.9, curve=EASE_OUT)
    camkey(60.0, D=11.6, rot=-1.2)
    # write camera channels: each consecutive pair = one segment with the second key's curve
    for k, path, idd, idx, conv in (('z', 'location', piv, 2, lambda v: v),
                                    ('rot', 'rotation_euler', piv, 2, math.radians),
                                    ('D', 'location', cam, 1, lambda v: -v)):
        ks = sorted(cam_keys[k], key=lambda x: x[0])
        # de-duplicate same time
        clean = []
        for s, v, c in ks:
            if clean and abs(clean[-1][0] - s) < 1e-6:
                clean[-1] = (s, v, c)
            else:
                clean.append((s, v, c))
        for (s0, v0, _), (s1, v1, c1) in zip(clean, clean[1:]):
            seg(idd, path, F(s0), F(s1), conv(v0), conv(v1), c1, idx)
    return sc, beats


# ---------------------------------------------------------------------------
# per-frame text (counter, timer, question number)
# ---------------------------------------------------------------------------
def frame_handler(scene, *_):
    f = scene.frame_current
    o = bpy.data.objects.get('COUNTER')
    if o and 'counter' in scene:
        f0, f1, n = scene['counter']
        u = min(max((f - f0) / (f1 - f0), 0.0), 1.0); u = 1 - (1 - u) ** 3
        v = int(round(n * u / 10) * 10)
        o.data.body = f'{v:,}'.replace(',', ' ') + ('+' if u >= 1 else '')
    t = bpy.data.objects.get('TIMER')
    if t and 'timer' in scene:
        f0, secs = scene['timer']
        s = max(secs - max(0, (f - f0)) // FPS * 1, 0)
        t.data.body = f'{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}'
    q = bpy.data.objects.get('QNUM')
    if q and 'qnum' in scene:
        f0, f1, n = scene['qnum']
        k = int(min(max((f - f0) / (f1 - f0), 0.0), 1.0) * (n - 1)) + 1
        q.data.body = f'Питання {k}'

def install_handler():
    bpy.app.handlers.frame_change_pre.clear()
    bpy.app.handlers.frame_change_pre.append(frame_handler)


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    sc, beats = build()
    install_handler()
    import json
    with open(os.path.join(HERE, 'cues.json'), 'w') as fh:
        json.dump(sorted(beats), fh)
    if args and args[0] == '--stills':
        os.makedirs(OUT, exist_ok=True)
        import time
        for s in args[1:]:
            f = F(float(s)); sc.frame_set(f)
            sc.render.filepath = os.path.join(OUT, f'still_{float(s):05.1f}.png')
            t = time.time(); bpy.ops.render.render(write_still=True)
            print(f'STILL {s}s frame {f} {time.time() - t:.1f}s', flush=True)
    elif args and args[0] == '--render':
        a, b = int(args[1]), int(args[2])
        os.makedirs(OUT, exist_ok=True)
        sc.frame_start, sc.frame_end = a, b
        sc.render.filepath = os.path.join(OUT, 'f_')
        sc.render.use_overwrite = False; sc.render.use_placeholder = True
        bpy.ops.render.render(animation=True)
    elif args and args[0] == '--save':
        bpy.ops.wm.save_as_mainfile(filepath=args[1])
