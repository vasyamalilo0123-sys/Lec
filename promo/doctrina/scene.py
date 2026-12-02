"""Doctrina promo — 60 s, 9:16, 30 fps. Procedural Blender 5.x scene.

Run:   python3 scene.py --stills 3 10 16 ...   (seconds; quick checks)
       python3 scene.py --render START END     (frame range, PNG sequence)
       python3 scene.py --save out.blend

Built with the installed skills: animation-direction (anim_lib: easing, overshoot,
stagger, beat structure), blender-cameras, blender-lighting, blender-materials,
blender-rendering (Cycles CPU preset), blender-compositing-nodes (bloom + grade),
orbital-hud-motion (HUD arcs), animation-quality-gate (contact sheet afterwards).
"""
import sys, math, random, os
sys.path.insert(0, '/root/.claude/skills/claude-animation/scripts')
import bpy
from mathutils import Vector, Matrix
from bpy_extras import anim_utils
import anim_lib as A

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('PROMO_OUT', os.path.join(HERE, 'frames'))

# --- Blender 5 layered-action fix for anim_lib.get_fcurve -------------------
def _get_fcurve(id_data, data_path, index=0, group="", action_name=None):
    A.ensure_action(id_data, action_name)
    ad = id_data.animation_data
    act = ad.action
    if ad.action_slot is None:
        slot = act.slots.new(id_type=id_data.id_type, name=id_data.name)
        ad.action_slot = slot
    cb = anim_utils.action_ensure_channelbag_for_slot(act, ad.action_slot)
    fc = cb.fcurves.find(data_path, index=index)
    if fc is None:
        fc = cb.fcurves.new(data_path, index=index)
    return fc
A.get_fcurve = _get_fcurve

FPS = 30
def F(s):  # seconds -> frame
    return int(round(1 + s * FPS))

random.seed(7)
FONT_DIR = '/usr/share/fonts/opentype/inter/'

# ---------------------------------------------------------------------------
# palette (own; brand colours of the site were not reachable)
# ---------------------------------------------------------------------------
def hexc(h, a=1.0):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (*c, a)

MINT = hexc('2EF2C4'); VIOLET = hexc('8B7BFF'); CORAL = hexc('FF5C72')
AMBER = hexc('FFC24B'); SKY = hexc('4FB6FF'); WHITE = hexc('F4F7FB')
GREY = hexc('7D8796'); INK = hexc('0B111C'); BG = hexc('03050A')

GAP = 60.0            # vertical distance between stations
def SZ(k):            # station centre z
    return -GAP * k

# ---------------------------------------------------------------------------
# scene + render
# ---------------------------------------------------------------------------
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, 60 * FPS
    sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
    sc.render.resolution_percentage = int(os.environ.get("PROMO_PCT", "100"))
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
    w.node_tree.nodes['Background'].inputs[1].default_value = 1.0
    return sc

def compositor(sc):
    """blender-compositing-nodes: bloom (Glare) + vignette-ish grade."""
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
    gl.inputs['Threshold'].default_value = 0.55
    gl.inputs['Strength'].default_value = 0.55
    gl.inputs['Size'].default_value = 0.6
    out = n.new('NodeGroupOutput')
    ng.links.new(rl.outputs['Image'], gl.inputs['Image'])
    ng.links.new(gl.outputs[0], out.inputs[0])
    sc.compositing_node_group = ng
    sc.render.compositor_device = "CPU"
    sc.render.compositor_denoise_device = "CPU"
    sc.render.use_compositing = os.environ.get("PROMO_COMP", "1") == "1"

# ---------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------
def mat_em(color, strength=1.0, name='em', alpha=1.0):
    """Emission with keyable alpha (Mix Shader fac = visibility)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    o = nt.nodes.new('ShaderNodeOutputMaterial')
    e = nt.nodes.new('ShaderNodeEmission')
    e.inputs[0].default_value = color; e.inputs[1].default_value = strength
    t = nt.nodes.new('ShaderNodeBsdfTransparent')
    mx = nt.nodes.new('ShaderNodeMixShader'); mx.name = 'MIX'
    mx.inputs[0].default_value = alpha
    nt.links.new(t.outputs[0], mx.inputs[1]); nt.links.new(e.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], o.inputs[0])
    e.name = 'EM'
    return m

def mat_surface(color, rough=0.35, metal=0.0, name='surf', em=None, em_str=0.0):
    """blender-materials: satin plastic / lacquered paper."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = color
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = 0.25
    if em:
        b.inputs['Emission Color'].default_value = em
        b.inputs['Emission Strength'].default_value = em_str
    return m

def mat_card():
    """Question card: dark face, glowing border + text stripes; colour from obj.color."""
    m = bpy.data.materials.new('card')
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); N = nt.nodes; L = nt.links
    out = N.new('ShaderNodeOutputMaterial')
    tc = N.new('ShaderNodeTexCoord')
    sep = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['UV'], sep.inputs[0])
    def math(op, a, b=None, v=None):
        nd = N.new('ShaderNodeMath'); nd.operation = op
        if isinstance(a, float): nd.inputs[0].default_value = a
        else: L.new(a, nd.inputs[0])
        if b is not None:
            if isinstance(b, float): nd.inputs[1].default_value = b
            else: L.new(b, nd.inputs[1])
        return nd.outputs[0]
    du = math('ABSOLUTE', math('SUBTRACT', sep.outputs[0], 0.5))
    dv = math('ABSOLUTE', math('SUBTRACT', sep.outputs[1], 0.5))
    border = math('GREATER_THAN', math('MAXIMUM', math('MULTIPLY', du, 1.0), math('MULTIPLY', dv, 1.0)), 0.455)
    # stripes: 4 text lines in the upper half
    v = sep.outputs[1]
    st = math('GREATER_THAN', math('FRACT', math('MULTIPLY', v, 9.0)), 0.62)
    band = math('MULTIPLY', math('GREATER_THAN', v, 0.30), math('LESS_THAN', v, 0.80))
    inx = math('MULTIPLY', math('GREATER_THAN', sep.outputs[0], 0.16), math('LESS_THAN', sep.outputs[0], 0.80))
    lines = math('MULTIPLY', math('MULTIPLY', st, band), inx)
    mask = math('MAXIMUM', border, math('MULTIPLY', lines, 0.35))
    oi = N.new('ShaderNodeObjectInfo')
    em = N.new('ShaderNodeEmission'); L.new(oi.outputs['Color'], em.inputs[0])
    strength = math('MULTIPLY', mask, oi.outputs['Alpha'])
    L.new(math('MULTIPLY', strength, 3.0), em.inputs[1])
    face = N.new('ShaderNodeEmission'); face.inputs[0].default_value = INK; face.inputs[1].default_value = 1.0
    add = N.new('ShaderNodeAddShader')
    L.new(em.outputs[0], add.inputs[0]); L.new(face.outputs[0], add.inputs[1])
    L.new(add.outputs[0], out.inputs[0])
    return m

# ---------------------------------------------------------------------------
# keyframe helpers (anim_lib under the hood)
# ---------------------------------------------------------------------------
def kv(idd, path, frame, value, index=0, interp='BEZIER', easing='AUTO'):
    A.key(idd, path, frame, value, index=index, interp=interp, easing=easing)

def fade(obj_or_mat, f0, f1, v0=0.0, v1=1.0, profile='product'):
    m = obj_or_mat if isinstance(obj_or_mat, bpy.types.Material) else obj_or_mat.active_material
    A.ease_move(m.node_tree, 'nodes["MIX"].inputs[0].default_value', f0, f1, v0, v1, profile=profile)

def show(obj, f_in, f_out=None, dur=12, rise=0.35):
    """Fade + small rise in; fade out."""
    fade(obj, f_in, f_in + dur, 0.0, 1.0)
    z = obj.location.z
    A.ease_move(obj, 'location', f_in, f_in + dur + 4, z - rise, z, index=2, profile='release')
    if f_out:
        fade(obj, f_out, f_out + 10, 1.0, 0.0)

def strength_key(mat, frame, value):
    kv(mat.node_tree, 'nodes["EM"].inputs[1].default_value', frame, value)

# ---------------------------------------------------------------------------
# primitives
# ---------------------------------------------------------------------------
_fonts = {}
def font(w):
    if w not in _fonts:
        _fonts[w] = bpy.data.fonts.load(FONT_DIR + f'InterDisplay-{w}.otf')
    return _fonts[w]

def link(o, coll=None):
    (coll or bpy.context.scene.collection).objects.link(o)
    return o

def text(body, size, loc, color=WHITE, weight='SemiBold', strength=1.2, align='CENTER',
         alpha=0.0, name=None, spacing=1.0):
    cu = bpy.data.curves.new(name or 'T', 'FONT')
    cu.body = body; cu.font = font(weight); cu.size = size
    cu.align_x = align; cu.align_y = 'CENTER'
    cu.space_character = spacing
    o = link(bpy.data.objects.new(name or ('T_' + body[:12]), cu))
    o.location = loc; o.rotation_euler = (math.radians(90), 0, 0)
    o.data.materials.append(mat_em(color, strength, 'm_' + body[:10], alpha))
    return o

def poly_curve(points_list, bevel=0.04, name='C', cyclic=False):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = bevel; cu.bevel_resolution = 2; cu.use_fill_caps = True
    cu.bevel_factor_mapping_start = 'SEGMENTS'; cu.bevel_factor_mapping_end = 'SEGMENTS'
    for pts in points_list:
        sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
        for p, c in zip(sp.points, pts):
            p.co = (c[0], c[1], c[2], 1)
        sp.use_cyclic_u = cyclic
    return link(bpy.data.objects.new(name, cu))

def draw_on(obj, f0, f1, profile='linear', start=0.0, end=1.0):
    A.ease_move(obj.data, 'bevel_factor_end', f0, f1, start, end, profile=profile)

def circle_pts(r, n=160, a0=0.0, a1=2 * math.pi, y=0.0):
    return [(r * math.cos(a0 + (a1 - a0) * i / (n - 1)), y, r * math.sin(a0 + (a1 - a0) * i / (n - 1))) for i in range(n)]

def rbox(sx, sz, depth, color, name, bevel=0.08, **kw):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.active_object; o.name = name
    o.scale = (sx, depth, sz)
    bpy.ops.object.transform_apply(scale=True)
    md = o.modifiers.new('bev', 'BEVEL'); md.width = bevel; md.segments = 4
    o.data.materials.append(color if isinstance(color, bpy.types.Material) else mat_surface(color, name='m_' + name, **kw))
    for p in o.data.polygons: p.use_smooth = True
    return o

def empty(name, loc=(0, 0, 0)):
    e = link(bpy.data.objects.new(name, None)); e.location = loc; return e

def area_light(name, loc, rot, energy, color=(1, 1, 1), size=4.0):
    d = bpy.data.lights.new(name, 'AREA'); d.energy = energy; d.size = size; d.color = color[:3]
    o = link(bpy.data.objects.new(name, d)); o.location = loc; o.rotation_euler = rot
    return o

def station_lights(z):
    """blender-lighting: soft key from upper-left front, cool rim from behind."""
    area_light('key', (-6, -8, z + 6), (math.radians(60), 0, math.radians(-35)), 900, (1, .96, .9), 6)
    area_light('rim', (5, 6, z + 4), (math.radians(-60), 0, math.radians(145)), 700, (.6, .85, 1), 5)

# ---------------------------------------------------------------------------
# ECG
# ---------------------------------------------------------------------------
def ecg(x, peaks, amp=1.0):
    """P-QRS-T complex centred at each peak x (width ~1.1 units)."""
    y = 0.0
    for p in peaks:
        d = x - p
        y += 0.16 * math.exp(-((d + 0.42) / 0.07) ** 2)      # P
        y += -0.22 * math.exp(-((d + 0.08) / 0.025) ** 2)    # Q
        y += 1.55 * math.exp(-((d) / 0.035) ** 2)            # R
        y += -0.42 * math.exp(-((d - 0.08) / 0.03) ** 2)     # S
        y += 0.30 * math.exp(-((d - 0.42) / 0.11) ** 2)      # T
    return y * amp

# ===========================================================================
# BUILD
# ===========================================================================
def build():
    sc = reset()
    compositor(sc)
    card_mat = mat_card()
    beats = []        # audio cue list (seconds, kind)

    # ------------------------------------------------------------- camera rig
    piv = empty('CAM_PIVOT')
    cd = bpy.data.cameras.new('CAM')
    A.set_camera_obj = None
    cam = link(bpy.data.objects.new('CAM', cd))
    cam.parent = piv
    cam.rotation_euler = (math.radians(90), 0, 0)
    cd.lens = 40; cd.sensor_fit = 'HORIZONTAL'; cd.sensor_width = 36
    cd.clip_end = 400
    cd.dof.use_dof = True; cd.dof.aperture_fstop = 8.0
    focus = empty('CAM_FOCUS'); focus.parent = piv
    cd.dof.focus_object = focus
    sc.camera = cam

    def camkey(s, z=None, rot=None, D=None, interp='BEZIER'):
        f = F(s)
        if z is not None: kv(piv, 'location', f, z, index=2, interp=interp)
        if rot is not None: kv(piv, 'rotation_euler', f, math.radians(rot), index=2, interp=interp)
        if D is not None:
            kv(cam, 'location', f, -D, index=1, interp=interp)
            kv(focus, 'location', f, 0.0, index=1)

    # ======================================================= S1 HOOK 0–6 s
    z0 = 0.0
    peaks = [-3.2, 0.2, 3.6]
    xs = [-6.0 + 12.0 * i / 899 for i in range(900)]
    pts = [(x, -0.2, z0 + ecg(x, peaks)) for x in xs]
    line = poly_curve([pts], bevel=0.035, name='ECG')
    lm = mat_em(CORAL, 4.0, 'ecg', 1.0); line.data.materials.append(lm)
    t0, t1 = 0.4, 5.6
    draw_on(line, F(t0), F(t1), 'linear')
    line.data.bevel_factor_start = 0.0
    # trailing tail: start follows end with delay (monitor sweep)
    A.ease_move(line.data, 'bevel_factor_start', F(t0 + 1.6), F(t1 + 1.6), 0.0, 1.0, profile='linear')
    head = None
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.09, segments=24, ring_count=12)
    head = bpy.context.active_object; head.name = 'ECG_HEAD'
    hm = mat_em(WHITE, 12.0, 'head', 1.0); head.data.materials.append(hm)
    for f in range(F(t0), F(t1) + 1):
        u = (f - F(t0)) / (F(t1) - F(t0))
        x = -6 + 12 * u
        kv(head, 'location', f, x, 0, 'LINEAR'); kv(head, 'location', f, -0.2, 1, 'LINEAR')
        kv(head, 'location', f, z0 + ecg(x, peaks), 2, 'LINEAR')
    for p in peaks:
        ts = t0 + (p + 6) / 12 * (t1 - t0)
        beats.append((ts, 'heart'))
        strength_key(lm, F(ts) - 2, 4.0); strength_key(lm, F(ts), 14.0); strength_key(lm, F(ts) + 8, 4.0)
    # fade line + head into the burst
    fade(lm, F(5.7), F(6.4), 1.0, 0.0)
    A.ease_move(head, 'scale', F(5.6), F(6.0), 1.0, 5.0, index=0); A.ease_move(head, 'scale', F(5.6), F(6.0), 1.0, 5.0, index=1); A.ease_move(head, 'scale', F(5.6), F(6.0), 1.0, 5.0, index=2)
    fade(hm, F(5.8), F(6.3), 1.0, 0.0)

    t_a = text('До Кроку —', 0.62, (0, -0.5, z0 + 5.4), GREY, 'Medium')
    t_b = text('7 днів', 1.7, (0, -0.5, z0 + 4.0), WHITE, 'Bold')
    show(t_a, F(1.0), F(5.4)); show(t_b, F(1.5), F(5.4))
    t_c = text('а в голові — хаос', 0.55, (0, -0.5, z0 - 4.2), GREY, 'Medium')
    show(t_c, F(3.3), F(5.4))

    camkey(0.0, z=0, rot=0, D=15.0)
    camkey(5.8, D=12.6)

    # ======================================================= S2 CHAOS 6–14 s
    burst_t = 6.0; beats.append((burst_t, 'burst'))
    head_world = Vector((6.0, -0.2, z0))
    PIV_LOC = Vector((0, 4.0, z0))
    n_cards = 420
    pivots = []
    for k in range(6):
        p = empty(f'VORTEX_{k}', PIV_LOC)
        pivots.append(p)
    order_t = 15.0     # arrival frame of the ordered layout
    pull_t = 13.4      # start of the pull into order
    # pivot angles: 0 at burst, linear spin, ease-out to rest at order_t
    piv_angle = {}
    for k, p in enumerate(pivots):
        w = (0.55 + 0.18 * k) * (1 if k % 2 == 0 else -1)      # rad/s
        a_pull = w * (pull_t - burst_t)
        a_end = a_pull + w * 0.6
        kv(p, 'rotation_euler', F(burst_t), 0.0, 2, 'LINEAR')
        kv(p, 'rotation_euler', F(pull_t), a_pull, 2, 'LINEAR')
        kv(p, 'rotation_euler', F(order_t), a_end, 2, 'QUAD', 'EASE_OUT')
        piv_angle[k] = (0.0, a_end)

    def to_local(world, ang):
        v = Vector(world) - PIV_LOC
        return Matrix.Rotation(-ang, 4, 'Z') @ v

    # ordered targets: rings around the logo + a library wall behind
    ring_targets = []
    for r, n in ((3.1, 22), (4.1, 30), (5.1, 38)):
        for i in range(n):
            a = 2 * math.pi * i / n + r
            ring_targets.append(((r * math.cos(a), 1.0, z0 + 0.6 + r * math.sin(a)), 0.42, a))
    wall_targets = []
    cols, rows = 14, 24
    for j in range(rows):
        for i in range(cols):
            wall_targets.append(((-11.05 + i * 1.7, 16.0, z0 + 0.6 - 20.7 + j * 1.8), 1.0, None))
    random.shuffle(wall_targets)
    targets = ring_targets + wall_targets[: n_cards - len(ring_targets)]

    plane_me = bpy.data.meshes.new('cardmesh')
    w2, h2 = 0.45, 0.62
    plane_me.from_pydata([(-w2, 0, -h2), (w2, 0, -h2), (w2, 0, h2), (-w2, 0, h2)], [], [(0, 1, 2, 3)])
    uv = plane_me.uv_layers.new()
    for li, c in zip(range(4), [(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[li].uv = c
    plane_me.materials.append(card_mat)
    palette = [MINT, VIOLET, SKY, CORAL, AMBER]
    for i in range(n_cards):
        k = i % len(pivots)
        p = pivots[k]
        o = link(bpy.data.objects.new(f'card{i}', plane_me))
        o.parent = p
        col = random.choices(palette, weights=[4, 3, 2, 1, 1])[0]
        # chaos position (pivot-local)
        r = random.uniform(2.0, 5.6); th = random.uniform(0, 2 * math.pi)
        chaos = Vector((r * math.cos(th), r * math.sin(th), random.uniform(-10.5, 10.5)))
        rot0 = Vector((random.uniform(0, 6.3), random.uniform(0, 6.3), random.uniform(0, 6.3)))
        start = to_local(head_world, 0.0)
        fb = F(burst_t) + A.stagger(0, i % 9, 1)
        fa = fb + F(0.9) - 1 + random.randint(0, 10)
        o.location = start; o.scale = (0.2, 0.2, 0.2)
        # burst out
        A.key_vector(o, 'location', fb, start)
        A.key_vector(o, 'location', fa, chaos, interp='QUART', easing='EASE_OUT')
        A.key_vector(o, 'scale', fb, (0.2, 0.2, 0.2))
        A.key_vector(o, 'scale', fa, (1, 1, 1), interp='BACK', easing='EASE_OUT')
        # drift inside chaos (slow vertical float)
        fp = F(pull_t) + random.randint(0, 12)
        drift = chaos + Vector((0, 0, random.uniform(-1.2, 1.2)))
        A.key_vector(o, 'location', fp, drift)
        A.key_vector(o, 'rotation_euler', fb, rot0)
        spin = Vector((random.uniform(-3, 3), random.uniform(-3, 3), random.uniform(-3, 3)))
        A.key_vector(o, 'rotation_euler', fp, rot0 + spin)
        # order
        tgt, scl, ang = targets[i]
        _, a_end = piv_angle[k]
        loc_t = to_local(tgt, a_end)
        fo = F(order_t) + random.randint(-6, 10)
        A.key_vector(o, 'location', fo, loc_t, interp='CUBIC', easing='EASE_IN_OUT')
        # face the camera: world rot = identity -> local rot = -a_end about Z
        tr = Vector((0, 0, -a_end))
        if ang is not None:
            tr = Vector((0, -(ang - math.pi / 2), -a_end))   # tangent to ring (roll in plane)
            tr = Vector((0, 0, -a_end))
        A.key_vector(o, 'rotation_euler', fo, tr, interp='CUBIC', easing='EASE_IN_OUT')
        A.key_vector(o, 'scale', fo, (scl, scl, scl), interp='CUBIC', easing='EASE_IN_OUT')
        # colour/brightness (Object Info Color/Alpha)
        bright = 1.0
        A.key_vector(o, 'color', fb, col[:3]); kv(o, 'color', fb, 0.55, 3)
        kv(o, 'color', fp, 0.55, 3)
        if ang is not None:
            A.key_vector(o, 'color', fo, MINT[:3]); kv(o, 'color', fo + 6, 1.4, 3); kv(o, 'color', fo + 30, 0.9, 3)
        else:
            A.key_vector(o, 'color', fo, col[:3]); kv(o, 'color', fo, 0.09, 3)
    beats.append((pull_t, 'riser_end'))

    # counter text (handler updates body)
    cnt = text('0', 1.45, (0, -5.0, z0 + 1.2), WHITE, 'Bold', 1.6, name='COUNTER')
    cnt.scale = (0.62, 0.62, 0.62)
    cap1 = text('питань', 0.6, (0, -5.0, z0 + 0.2), GREY, 'Medium'); cap1.scale = (0.62,) * 3
    cap2 = text('490 буклетів  ·  Крок 1, 2, 3, М, Б', 0.42, (0, -5.0, z0 - 0.7), GREY, 'Medium'); cap2.scale = (0.62,) * 3
    q = text('Як це все вивчити?', 0.78, (0, -5.0, z0 - 2.6), WHITE, 'SemiBold'); q.scale = (0.62,) * 3
    # dark plate behind the numbers for legibility
    plate = rbox(9.6, 9.8, 0.02, mat_em(BG, 1.0, 'plate', 0.0), 'PLATE', bevel=0.3)
    plate.location = (0, -4.6, z0 - 0.4); plate.scale = (0.62,) * 3
    fade(plate, F(6.8), F(7.4), 0.0, 0.97); fade(plate, F(13.0), F(13.6), 0.97, 0.0)
    show(cnt, F(7.0), F(13.0), rise=0.2); show(cap1, F(7.3), F(13.0), rise=0.2)
    show(cap2, F(9.6), F(13.0), rise=0.2); show(q, F(11.0), F(13.0), rise=0.2)
    sc['counter'] = (F(7.0), F(9.4), 90000)
    for s in (7.0, 7.5, 8.0, 8.4, 8.8, 9.1, 9.4):
        beats.append((s, 'tick'))
    beats.append((9.6, 'pop')); beats.append((11.0, 'pop'))
    beats.append((12.0, 'riser'))

    camkey(7.5, D=13.4, rot=0)
    camkey(13.4, rot=-7)

    # ======================================================= S3 LOGO 14–20 s
    def make_logo(cz, t_start, big=1.0, name='LOGO'):
        R = 1.65 * big
        ring = poly_curve([circle_pts(R, 200, math.pi / 2, math.pi / 2 + 2 * math.pi, y=-0.3)],
                          bevel=0.07 * big, name=name + '_ring')
        ring.location.z = cz + 0.6 * big
        rm = mat_em(MINT, 3.0, name + 'ring', 1.0); ring.data.materials.append(rm)
        draw_on(ring, F(t_start), F(t_start + 0.8), 'product')
        xs2 = [-2.4 * big + 4.8 * big * i / 399 for i in range(400)]
        pk = [0.15 * big]
        pts2 = [(x, -0.35, cz + 0.6 * big + ecg(x / big, [0.15], 0.75) * big) for x in xs2]
        pl = poly_curve([pts2], bevel=0.06 * big, name=name + '_pulse')
        pm = mat_em(WHITE, 3.5, name + 'pulse', 1.0); pl.data.materials.append(pm)
        draw_on(pl, F(t_start + 0.6), F(t_start + 1.3), 'release')
        hit = t_start + 1.3
        strength_key(rm, F(hit) - 1, 3.0); strength_key(rm, F(hit) + 1, 16.0); strength_key(rm, F(hit) + 14, 3.0)
        strength_key(pm, F(hit) - 1, 3.5); strength_key(pm, F(hit) + 1, 18.0); strength_key(pm, F(hit) + 14, 3.5)
        # ring scale pop
        kv(ring, 'scale', F(hit), 1.0, 0); kv(ring, 'scale', F(hit) + 4, 1.08, 0); kv(ring, 'scale', F(hit) + 12, 1.0, 0)
        kv(ring, 'scale', F(hit), 1.0, 2); kv(ring, 'scale', F(hit) + 4, 1.08, 2); kv(ring, 'scale', F(hit) + 12, 1.0, 2)
        return ring, pl, hit

    ring, pulse, hit = make_logo(z0, 14.3)
    beats.append((hit, 'impact'))
    wm = text('Doctrina', 1.5, (0, -0.4, z0 - 2.7), WHITE, 'SemiBold', 1.4, spacing=1.02)
    tg = text('тести Крок з поясненнями', 0.5, (0, -0.4, z0 - 3.75), MINT, 'Medium', 1.6)
    show(wm, F(hit) + 2, F(19.3)); show(tg, F(hit) + 8, F(19.3))
    plate2 = rbox(8.4, 2.7, 0.02, mat_em(BG, 1.0, 'plate2', 0.0), 'PLATE2', bevel=0.4)
    plate2.location = (0, 0.3, z0 - 3.1)
    fade(plate2, F(hit), F(hit) + 8, 0.0, 0.97)

    # HUD arcs around the logo (orbital-hud-motion: broken arcs, counter-rotation, sparse dots)
    def hud(cz, R, t_in, name, big=1.0):
        objs = []
        specs = [(R * 1.32, 0.012, [(0.1, 1.2), (1.5, 2.9), (3.3, 5.6)], 7, MINT, 0.9),
                 (R * 1.55, 0.008, [(i * 0.35, i * 0.35 + 0.18) for i in range(18)], -4, WHITE, 0.5)]
        for j, (rr, bv, segs, deg, colr, st) in enumerate(specs):
            splines = [circle_pts(rr, 40, a, b, y=0.2) for a, b in segs]
            o = poly_curve(splines, bevel=bv * big * 2, name=f'{name}_hud{j}')
            o.location.z = cz + 0.6 * big
            mm = mat_em(colr, st * 2, f'{name}hud{j}', 0.0); o.data.materials.append(mm)
            fade(mm, F(t_in) + j * 5, F(t_in + 0.8) + j * 5, 0.0, 1.0)
            kv(o, 'rotation_euler', F(t_in), 0.0, 1, 'LINEAR')
            kv(o, 'rotation_euler', F(t_in + 6), math.radians(deg), 1, 'LINEAR')
            objs.append(o)
        # sparse marker dots
        for d in range(3):
            a = 0.6 + d * 2.1
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07 * big, segments=16, ring_count=8)
            s = bpy.context.active_object
            s.location = (R * 1.32 * math.cos(a), 0.2, cz + 0.6 * big + R * 1.32 * math.sin(a))
            mm = mat_em(WHITE, 6, f'{name}dot{d}', 0.0); s.data.materials.append(mm)
            fade(mm, F(t_in + 0.4 + d * 0.25), F(t_in + 0.6 + d * 0.25), 0, 1)
        return objs
    hud(z0, 1.65, 15.8, 'H1')
    station_lights(z0)

    camkey(14.6, D=13.4)
    camkey(17.2, rot=3, D=11.6)
    camkey(19.5, z=z0, rot=3.5, D=11.4)

    # ======================================================= FEATURES
    trans = []   # (t_start, t_end, z)

    def feature_title(cz, title, sub, t_in, t_out, sub_color=MINT):
        a = text(title, 0.82, (0, -0.6, cz + 6.6), WHITE, 'SemiBold')
        b = text(sub, 0.46, (0, -0.6, cz + 5.65), sub_color, 'Medium')
        show(a, F(t_in), F(t_out)); show(b, F(t_in + 0.25), F(t_out))
        return a, b

    def caption(cz, body, t_in, t_out, z=-6.2, color=GREY, size=0.44):
        c = text(body, size, (0, -0.6, cz + z), color, 'Medium')
        show(c, F(t_in), F(t_out))
        return c

    # ---------------------------------------------------- F1 booklets 20–26
    z1 = SZ(1); T1 = 20.2
    station_lights(z1)
    feature_title(z1, 'Буклети всіх років', 'Крок 1  ·  2  ·  3  ·  М  ·  Б', T1 + 0.3, 25.4)
    labels = ['1', '2', '3', 'М', 'Б']
    cols5 = [MINT, VIOLET, SKY, CORAL, AMBER]
    for i, (lab, colr) in enumerate(zip(labels, cols5)):
        x = -3.6 + i * 1.8
        grp = empty(f'BK{i}', (x, 0, z1 + 0.3))
        fd = F(T1 + 0.4) + A.stagger(0, i, 4)
        # drop with overshoot (product_drop feel)
        A.key(grp, 'location', fd, z1 + 9.0, index=2, interp='QUAD', easing='EASE_IN')
        A.key(grp, 'location', fd + 12, z1 + 0.3, index=2)
        kv(grp, 'location', fd + 16, z1 + 0.55, 2); kv(grp, 'location', fd + 22, z1 + 0.3, 2)
        beats.append(((fd + 12 - 1) / FPS, 'thud'))
        pages = []
        for j in range(7):
            pg = rbox(1.56, 2.3, 0.05, mat_surface(hexc('E8ECF2'), 0.6, name=f'pg{i}{j}'), f'page{i}_{j}', bevel=0.02)
            pg.parent = grp; pg.location = (0, 0.06 + j * 0.055, 0)
            pages.append(pg)
            fe = F(22.4) + A.stagger(0, i, 3) + j * 2
            # exploded view: pages spread in depth and fan upward
            A.key_vector(pg, 'location', fe, (0, 0.06 + j * 0.055, 0))
            A.key_vector(pg, 'location', fe + 18, (0.05 * j, 0.6 + j * 0.62, 0.22 * j), interp='CUBIC', easing='EASE_OUT')
            A.key_vector(pg, 'rotation_euler', fe, (0, 0, 0))
            A.key_vector(pg, 'rotation_euler', fe + 18, (math.radians(-4 * j), math.radians(2 * j), 0), interp='CUBIC', easing='EASE_OUT')
        cov = rbox(1.64, 2.4, 0.08, mat_surface(colr, 0.3, name=f'cov{i}', em=colr, em_str=0.6), f'cover{i}', bevel=0.04)
        cov.parent = grp; cov.location = (0, 0, 0)
        lt = text(lab, 1.15, (0, -0.06, 0.25), INK, 'Bold', 1.0, alpha=1.0); lt.parent = grp
        kt = text('КРОК', 0.26, (0, -0.06, -0.75), INK, 'SemiBold', 1.0, alpha=1.0); kt.parent = grp
        lt.location = (0, -0.06, 0.25); kt.location = (0, -0.06, -0.75)
    beats.append((22.4, 'whoosh_soft'))
    c1 = text('490 буклетів  ·  90 000+ питань', 0.5, (0, -0.6, z1 - 4.6), WHITE, 'SemiBold')
    show(c1, F(23.4), F(25.4))

    # ---------------------------------------------------- F2 explanation 26–32
    z2 = SZ(2); T2 = 26.2
    station_lights(z2)
    feature_title(z2, 'Пояснення', 'до кожного питання', T2 + 0.3, 31.4)
    cardp = empty('QCARD', (0, 0, z2 - 0.2))
    body = rbox(6.6, 8.4, 0.14, mat_surface(hexc('121A2A'), 0.35, name='qbody'), 'QBODY', bevel=0.35)
    body.parent = cardp
    edge = poly_curve([[(-3.3 + 0.0, -0.08, -4.2), (3.3, -0.08, -4.2), (3.3, -0.08, 4.2), (-3.3, -0.08, 4.2), (-3.3, -0.08, -4.2)]], 0.025, 'QEDGE')
    edge.data.materials.append(mat_em(MINT, 2.5, 'qedge', 1.0)); edge.parent = cardp
    # front: big question mark + stripes
    qm = text('?', 4.2, (0, -0.1, 0.9), MINT, 'Bold', 2.5, alpha=1.0); qm.parent = cardp; qm.location = (0, -0.1, 0.9)
    for k in range(3):
        bar = rbox(4.6 - k * 0.9, 0.18, 0.02, mat_em(GREY, 1.0, f'fbar{k}', 1.0), f'fbar{k}', bevel=0.08)
        bar.parent = cardp; bar.location = (0, -0.1, -2.0 - k * 0.55)
    # back (rotated 180 about Z, so it faces camera after the flip)
    back = empty('QBACK'); back.parent = cardp; back.rotation_euler = (0, 0, math.pi)
    opts = ['A', 'B', 'C', 'D', 'E']
    correct = 2
    for k, L_ in enumerate(opts):
        zz = 2.9 - k * 0.95
        row = rbox(5.4, 0.72, 0.03, mat_surface(hexc('1B2538'), 0.5, name=f'row{k}'), f'row{k}', bevel=0.2)
        row.parent = back; row.location = (0, -0.1, zz)
        lt = text(L_, 0.38, (-2.3, -0.14, zz), WHITE, 'SemiBold', 1.2, alpha=1.0); lt.parent = back; lt.location = (-2.3, -0.14, zz)
        bar = rbox(2.8 - (k % 3) * 0.5, 0.12, 0.01, mat_em(GREY, 0.9, f'obar{k}', 1.0), f'obar{k}', bevel=0.05)
        bar.parent = back; bar.location = (-0.4 - (k % 3) * 0.25, -0.14, zz)
        if k == correct:
            hl = rbox(5.5, 0.8, 0.02, mat_em(MINT, 2.0, 'hl', 0.0), 'HL', bevel=0.22)
            hl.parent = back; hl.location = (0, -0.07, zz)
            fade(hl, F(28.0), F(28.3), 0.0, 0.55)
            ck = poly_curve([[(1.95, -0.2, zz - 0.02), (2.12, -0.2, zz - 0.2), (2.45, -0.2, zz + 0.2)]], 0.05, 'CHECK')
            ck.parent = back; ck.location = (0, 0, 0)
            ck.data.materials.append(mat_em(WHITE, 5.0, 'ck', 1.0))
            draw_on(ck, F(28.1), F(28.45), 'release')
    beats.append((28.05, 'ding'))
    # explanation lines
    exl = text('Пояснення', 0.36, (-2.65, -0.14, -2.0), MINT, 'SemiBold', 1.8, align='LEFT', alpha=0.0)
    exl.parent = back; exl.location = (-2.65, -0.14, -2.0)
    fade(exl, F(28.6), F(28.9))
    for k in range(4):
        wbar = [5.2, 4.8, 5.0, 3.1][k]
        b = rbox(wbar, 0.13, 0.01, mat_em(WHITE, 0.8, f'ebar{k}', 1.0), f'ebar{k}', bevel=0.05)
        b.parent = back
        b.location = (-2.65 + wbar / 2, -0.14, -2.6 - k * 0.42)
        fe = F(28.8) + k * 4
        kv(b, 'scale', fe, 0.0, 0); kv(b, 'scale', fe + 9, 1.0, 0)
        kv(b, 'location', fe, -2.65, 0); kv(b, 'location', fe + 9, -2.65 + wbar / 2, 0)
    # flip with overshoot
    A.key(cardp, 'rotation_euler', F(27.0), 0.0, index=2)
    A.overshoot(cardp, 'rotation_euler', F(27.0), 0.0, math.pi, index=2, kind='prop')
    kv(cardp, 'location', F(27.0), z2 - 0.2, 2); kv(cardp, 'location', F(27.35), z2 + 0.25, 2); kv(cardp, 'location', F(27.8), z2 - 0.2, 2)
    beats.append((27.0, 'flip'))
    caption(z2, 'розбір, а не просто правильна відповідь', 29.6, 31.4, z=-5.6, color=WHITE, size=0.42)

    # ---------------------------------------------------- F3 spaced repetition 32–38
    z3 = SZ(3); T3 = 32.2
    station_lights(z3)
    feature_title(z3, 'Інтервальне', 'повторення', T3 + 0.3, 37.4)
    gx0, gx1, gz0, gz1 = -4.4, 4.4, z3 - 3.0, z3 + 3.2
    axes = poly_curve([[(gx0, 0, gz1), (gx0, 0, gz0), (gx1, 0, gz0)]], 0.02, 'AXES')
    am = mat_em(GREY, 1.0, 'axes', 0.0); axes.data.materials.append(am); fade(am, F(T3 + 0.2), F(T3 + 0.6))
    al = text('пам’ять', 0.32, (gx0 + 0.15, -0.1, gz1 + 0.35), GREY, 'Medium', align='LEFT'); show(al, F(T3 + 0.4))
    al2 = text('час', 0.32, (gx1, -0.1, gz0 - 0.4), GREY, 'Medium', align='RIGHT'); show(al2, F(T3 + 0.4))
    reviews = [0.0, 1.2, 3.0, 5.6]       # graph-x positions of reviews (rel.)
    def X(u):  # u in [0, 8]
        return gx0 + (gx1 - gx0) * u / 8.4
    def Zr(r):
        return gz0 + (gz1 - gz0 - 0.4) * r
    # without review (coral, dashed-ish fade)
    nr = [(X(u), -0.05, Zr(math.exp(-u / 1.2) * 0.92 + 0.04)) for u in [8.0 * i / 199 for i in range(200)]]
    ncur = poly_curve([nr], 0.03, 'NOREV'); nm = mat_em(CORAL, 2.2, 'norev', 1.0); ncur.data.materials.append(nm)
    draw_on(ncur, F(33.0), F(34.2), 'release')
    nlab = text('без повторення', 0.3, (X(5.6), -0.1, Zr(0.14) + 0.35), CORAL, 'Medium'); show(nlab, F(34.0))
    # with reviews: stability grows after each review
    pts3 = []
    stab = [1.0, 2.2, 4.5, 9.0]
    for i in range(400):
        u = 8.0 * i / 399
        k = max(j for j, rv in enumerate(reviews) if rv <= u)
        r = math.exp(-(u - reviews[k]) / stab[k]) * 0.92 + 0.04
        pts3.append((X(u), -0.1, Zr(r)))
    rcur = poly_curve([pts3], 0.05, 'REV'); rm3 = mat_em(MINT, 3.0, 'rev', 1.0); rcur.data.materials.append(rm3)
    draw_on(rcur, F(34.6), F(36.6), 'linear')
    for j, rv in enumerate(reviews[1:]):
        t = 34.6 + rv / 8.0 * 2.0
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.13, segments=16, ring_count=8)
        d = bpy.context.active_object
        d.location = (X(rv), -0.15, Zr(0.96))
        dm = mat_em(WHITE, 8, f'rdot{j}', 0.0); d.data.materials.append(dm)
        fade(dm, F(t) - 1, F(t) + 2)
        # ping ring (HUD blip)
        pr = poly_curve([circle_pts(0.3, 48, y=-0.15)], 0.015, f'ping{j}')
        pr.location = d.location.copy(); pr.location.y = 0
        pr.data.materials.append(mat_em(MINT, 4, f'pingm{j}', 1.0))
        pr.data.bevel_factor_end = 1.0
        for ax in (0, 2):
            kv(pr, 'scale', F(t) - 1, 0.0, ax); kv(pr, 'scale', F(t) + 12, 3.0, ax, 'QUAD', 'EASE_OUT')
        fade(pr.active_material, F(t) + 2, F(t) + 13, 1.0, 0.0)
        kv(pr, 'scale', F(t) - 1, 1.0, 1)
        beats.append((t, 'ping'))
        lb = text(f'повтор {j + 1}', 0.26, (X(rv), -0.1, gz0 - 0.4), WHITE, 'Medium'); show(lb, F(t))
    caption(z3, 'картка повертається саме тоді,', 36.4, 37.4, z=-4.9, color=WHITE, size=0.42)
    caption(z3, 'коли ти починаєш її забувати', 36.6, 37.4, z=-5.5, color=WHITE, size=0.42)

    # ---------------------------------------------------- F4 exam mode 38–44
    z4 = SZ(4); T4 = 38.2
    station_lights(z4)
    feature_title(z4, 'Режим іспиту', 'як на справжньому Кроці', T4 + 0.3, 43.4)
    tring = poly_curve([circle_pts(4.15, 220, math.pi / 2, math.pi / 2 - 2 * math.pi, y=0.1)], 0.07, 'TIMER')
    tring.location.z = z4 - 0.4
    tmm = mat_em(MINT, 3.0, 'timer', 1.0); tring.data.materials.append(tmm)
    draw_on(tring, F(T4 + 0.2), F(T4 + 0.9), 'product')
    A.ease_move(tring.data, 'bevel_factor_start', F(T4 + 1.2), F(43.4), 0.0, 0.62, profile='linear')
    trk = poly_curve([circle_pts(4.15, 220, y=0.15)], 0.03, 'TRACK')
    trk.location.z = z4 - 0.4
    tkm = mat_em(GREY, 0.4, 'track', 0.0); trk.data.materials.append(tkm); fade(tkm, F(T4), F(T4 + 0.5))
    trk.data.bevel_factor_end = 1.0
    # grid of question tiles
    n_side = 10; pitch = 0.5
    tile_me = bpy.data.meshes.new('tile')
    s_ = 0.19
    tile_me.from_pydata([(-s_, 0, -s_), (s_, 0, -s_), (s_, 0, s_), (-s_, 0, s_)], [], [(0, 1, 2, 3)])
    base_me = tile_me.copy()
    tiles_t = []
    m_empty = mat_em(hexc('1E2840'), 1.0, 'tile_empty', 1.0)
    m_ok = mat_em(MINT, 2.4, 'tile_ok', 1.0)
    m_bad = mat_em(CORAL, 2.4, 'tile_bad', 1.0)
    base_me.materials.append(m_empty)
    order = list(range(n_side * n_side))
    for idx in order:
        i, j = idx % n_side, idx // n_side
        x = -pitch * (n_side - 1) / 2 + i * pitch
        zz = z4 - 0.4 + pitch * (n_side - 1) / 2 - j * pitch
        base = link(bpy.data.objects.new(f'tb{idx}', base_me)); base.location = (x, 0.05, zz)
        ok = random.random() > 0.12
        top_me = tile_me.copy(); top_me.materials.clear(); top_me.materials.append(m_ok if ok else m_bad)
        top = link(bpy.data.objects.new(f'tt{idx}', top_me)); top.location = (x, 0.0, zz)
        fs = F(T4 + 1.2) + int(idx * (F(42.6) - F(T4 + 1.2)) / (n_side * n_side))
        for ax in range(3):
            kv(top, 'scale', fs - 1, 0.0, ax); kv(top, 'scale', fs + 3, 1.25, ax); kv(top, 'scale', fs + 6, 1.0, ax)
        top.scale = (0, 0, 0)
    for t in [T4 + 1.2 + k * 0.18 for k in range(int((42.6 - T4 - 1.2) / 0.18))]:
        beats.append((t, 'tile'))
    caption(z4, 'таймер, підрахунок балів, аналіз помилок', 41.2, 43.4, z=-5.4, color=WHITE, size=0.4)

    # ======================================================= S5 BUILD + S6 HERO 44–60
    z5 = SZ(5); T5 = 44.3
    # rising heartbeat: baseline climbs from bottom-left into the logo
    peaks5 = [-3.6, -1.8, 0.0, 1.8, 3.6]
    xs5 = [-5.6 + 11.2 * i / 1199 for i in range(1200)]
    # baseline rises as a smooth S: z from -6.2 (left) to +0.6*1 + logo centre (right), climbing per beat
    def base5(x):
        u = (x + 5.6) / 11.2
        return -6.0 + 6.6 * (u ** 1.35)
    pts5 = [(x, -0.3, z5 + base5(x) + ecg(x, peaks5, 0.8)) for x in xs5]
    line5 = poly_curve([pts5], 0.045, 'ECG5'); l5m = mat_em(MINT, 4.0, 'ecg5', 1.0)
    line5.data.materials.append(l5m)
    t5a, t5b = 44.5, 51.2
    draw_on(line5, F(t5a), F(t5b), 'linear')
    for p in peaks5:
        ts = t5a + (p + 5.6) / 11.2 * (t5b - t5a); beats.append((ts, 'heart2'))
        strength_key(l5m, F(ts) - 2, 4.0); strength_key(l5m, F(ts), 10.0); strength_key(l5m, F(ts) + 8, 4.0)
    head5 = None
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11, segments=24, ring_count=12)
    head5 = bpy.context.active_object; h5m = mat_em(WHITE, 12, 'head5', 1.0); head5.data.materials.append(h5m)
    for f in range(F(t5a), F(t5b) + 1):
        u = (f - F(t5a)) / (F(t5b) - F(t5a)); x = -5.6 + 11.2 * u
        kv(head5, 'location', f, x, 0, 'LINEAR'); kv(head5, 'location', f, -0.3, 1, 'LINEAR')
        kv(head5, 'location', f, z5 + base5(x) + ecg(x, peaks5, 0.8), 2, 'LINEAR')
    fade(h5m, F(t5b), F(t5b) + 6, 1.0, 0.0)
    fade(l5m, F(51.6), F(52.3), 1.0, 0.0)
    w1 = text('Не зубри.', 0.95, (0, -0.6, z5 + 6.4), WHITE, 'SemiBold')
    w2 = text('Розумій.', 0.95, (0, -0.6, z5 + 5.2), WHITE, 'SemiBold')
    w3 = text('Пам’ятай.', 0.95, (0, -0.6, z5 + 4.0), MINT, 'SemiBold', 2.0)
    show(w1, F(45.3), F(51.4)); show(w2, F(46.9), F(51.4)); show(w3, F(48.5), F(51.4))
    beats.append((45.3, 'pop')); beats.append((46.9, 'pop')); beats.append((48.5, 'pop'))
    beats.append((50.2, 'riser'))

    # HERO lockup
    zr = z5 + 1.4
    ring2, pulse2, hit2 = make_logo(zr, 51.0, big=1.15, name='LOGO2')
    beats.append((hit2, 'final'))
    hud(zr, 1.65 * 1.15, hit2 + 0.2, 'H2', big=1.15)
    wm2 = text('Doctrina', 1.65, (0, -0.4, zr - 3.2), WHITE, 'SemiBold', 1.4, spacing=1.02)
    tg2 = text('тести Крок 1, 2, 3, М, Б з поясненнями', 0.42, (0, -0.4, zr - 4.4), GREY, 'Medium', 1.4)
    show(wm2, F(hit2) + 3); show(tg2, F(hit2) + 9)
    # CTA pill
    pill_w, pill_h = 5.6, 1.1
    cx, cz_ = 0.0, zr - 6.3
    pill = []
    import itertools
    rr = pill_h / 2
    pp = []
    for i in range(41):
        a = math.pi / 2 + math.pi * i / 40
        pp.append((cx - pill_w / 2 + rr + rr * math.cos(a), -0.3, cz_ + rr * math.sin(a)))
    for i in range(41):
        a = -math.pi / 2 + math.pi * i / 40
        pp.append((cx + pill_w / 2 - rr + rr * math.cos(a), -0.3, cz_ + rr * math.sin(a)))
    pp.append(pp[0])
    pl_ = poly_curve([pp], 0.03, 'PILL'); plm = mat_em(MINT, 3.0, 'pill', 1.0); pl_.data.materials.append(plm)
    draw_on(pl_, F(hit2 + 1.0), F(hit2 + 1.8), 'product')
    url = text('doctrina.space', 0.56, (0, -0.4, cz_), WHITE, 'SemiBold', 1.5)
    show(url, F(hit2 + 1.6), rise=0.15)
    beats.append((hit2 + 1.6, 'pop'))
    station_lights(z5)
    # global fade out last 0.4 s via world? -> handled in ffmpeg
    camkey(44.3, z=z5, rot=0, D=13.2)
    camkey(51.0, D=12.4)
    camkey(53.0, D=11.9)
    camkey(60.0, D=11.6, rot=-1.2)

    # ------------------------------------------------------- transitions (whips)
    def whip(t0, t1, z_to, D_to, rot_to=0.0):
        camkey(t1, z=z_to, rot=rot_to, D=D_to)
        beats.append((t0, 'whoosh'))
    # holds before each whip
    camkey(19.55, z=z0, rot=3.5, D=11.4)
    whip(19.55, 20.2, z1, 12.2)
    camkey(22.4, z=z1, rot=0, D=12.2)
    camkey(25.55, z=z1, rot=7, D=11.6)
    whip(25.55, 26.2, z2, 12.4, 0)
    camkey(31.55, z=z2, rot=0, D=10.8)
    whip(31.55, 32.2, z3, 12.0, 0)
    camkey(37.55, z=z3, rot=-4, D=11.6)
    whip(37.55, 38.2, z4, 12.4, 0)
    camkey(43.55, z=z4, rot=5, D=11.3)
    whip(43.55, 44.3, z5, 13.2, 0)

    # tidy whips: CUBIC ease in/out on camera pivot z
    return sc, beats


# ---------------------------------------------------------------------------
# counter handler
# ---------------------------------------------------------------------------
def counter_handler(scene, *_):
    o = bpy.data.objects.get('COUNTER')
    if not o:
        return
    f0, f1, n = scene.get('counter', (0, 1, 0))
    f = scene.frame_current
    u = min(max((f - f0) / (f1 - f0), 0.0), 1.0)
    u = 1 - (1 - u) ** 3
    v = int(round(n * u / 10) * 10)
    s = f'{v:,}'.replace(',', ' ')
    o.data.body = s + ('+' if u >= 1 else '')

def install_handler():
    bpy.app.handlers.frame_change_pre.clear()
    bpy.app.handlers.frame_change_pre.append(counter_handler)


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
