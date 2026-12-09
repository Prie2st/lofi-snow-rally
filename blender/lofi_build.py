"""Build Lofi the Yeti (seated, sled pose) as a toon-shaded, outlined game mesh.
Run: blender -b --factory-startup --python lofi_build.py -- <render_dir> <glb_path>
Blender coords: Z up, character faces -Y. glTF export turns -Y into +Z (game forward).
"""
import bpy, bmesh, math, random, sys, json, os
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:]
RENDER_DIR, GLB_PATH = argv[0], argv[1]
random.seed(7)
# Optional pose override (used by kart_build.py): {"elbow", "wrist", "knee", "ankle", "grip": {"center", "axis"}}
POSE = json.loads(os.environ.get('LOFI_POSE', '{}'))
NO_EXPORT = bool(os.environ.get('LOFI_NO_EXPORT'))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def lin(h):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)

def material(name, hexcol):
    m = bpy.data.materials.new(name)
    c = lin(hexcol)
    m.diffuse_color = (*c, 1)
    m.use_backface_culling = True
    try:
        m.use_nodes = True
    except Exception:
        pass
    if m.node_tree:
        b = m.node_tree.nodes.get('Principled BSDF')
        if b:
            b.inputs['Base Color'].default_value = (*c, 1)
            b.inputs['Roughness'].default_value = 0.9
    return m

M = {
    'Fur': material('Fur', '#F4F7FB'),
    'Skin': material('Skin', '#5E8EDB'),
    'SkinDark': material('SkinDark', '#3F6DC2'),
    'Muzzle': material('Muzzle', '#D3D9E1'),
    'EyeWhite': material('EyeWhite', '#FFFFFF'),
    'Pupil': material('Pupil', '#101418'),
    'Outline': material('Outline', '#0E141C'),
}

# ---------- metaball helpers ----------
def capsule(a, b, r):
    a, b = Vector(a), Vector(b); d = b - a
    return ('CAPSULE', (a + b) / 2, r, d.length / 2, Vector((1, 0, 0)).rotation_difference(d.normalized()))
def ell(co, s, r=1.0): return ('ELLIPSOID', Vector(co), r, s)
def ball(co, r): return ('BALL', Vector(co), r)

def metaball(name, elems, res=0.04):
    mb = bpy.data.metaballs.new(name)
    mb.resolution = res; mb.render_resolution = res; mb.threshold = 0.6
    ob = bpy.data.objects.new(name, mb); scene.collection.objects.link(ob)
    for e in elems:
        el = mb.elements.new()
        el.type = e[0]; el.co = e[1]; el.radius = e[2]
        if e[0] == 'ELLIPSOID':
            el.size_x, el.size_y, el.size_z = e[3]
        elif e[0] == 'CAPSULE':
            el.size_x = e[3]; el.rotation = e[4]
    return ob

def to_mesh(ob, name):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    me.name = name
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    bpy.data.objects.remove(ob)
    return o

# ---------- proportions (from the turnaround: broad shoulders, long arms, big blue hands/feet) ----------
SH = 0.56   # shoulder half-width
L = {  # left side (+X); right side mirrors
    'shoulder': (SH, 0.12, 1.30), 'elbow': (0.80, 0.10, 0.74), 'wrist': (0.86, -0.28, 0.30),
    'hip': (0.30, -0.02, 0.32), 'knee': (0.34, -0.86, 0.40), 'ankle': (0.34, -1.24, 0.24),
}
for k in ('elbow', 'wrist', 'knee', 'ankle'):
    if k in POSE: L[k] = tuple(POSE[k])
GRIP = POSE.get('grip')
def mx(p, s): return (p[0] * s, p[1], p[2])

body_elems = [
    ell((0, 0.06, 0.40), (0.52, 0.44, 0.34)),
    ell((0, 0.14, 0.98), (0.60, 0.44, 0.54)),
    ball((0, -0.04, 0.66), 0.48),
    ball((0, 0.06, 1.48), 0.40),
]
for s in (1, -1):
    body_elems += [ball(mx(L['shoulder'], s), 0.40),
                   capsule(mx(L['hip'], s), mx(L['knee'], s), 0.30),
                   capsule(mx(L['knee'], s), mx(L['ankle'], s), 0.25)]
body_elems += [capsule(L['shoulder'], L['elbow'], 0.25), capsule(L['elbow'], L['wrist'], 0.23)]
armR_elems = [capsule(mx(L['shoulder'], -1), mx(L['elbow'], -1), 0.25), capsule(mx(L['elbow'], -1), mx(L['wrist'], -1), 0.23)]
head_elems = [ell((0, 0.04, 1.95), (0.64, 0.60, 0.66)), ell((0, 0.0, 1.74), (0.68, 0.54, 0.46))]

body = to_mesh(metaball('LofiBodyMB', body_elems), 'Lofi_Body')
armR = to_mesh(metaball('LofiArmMB', armR_elems), 'Lofi_ArmR_Fur')
head = to_mesh(metaball('LofiHeadMB', head_elems), 'Lofi_Head_Fur')
for o in (body, armR, head):
    o.data.materials.append(M['Fur']); o.data.materials.append(M['Outline'])
    o.data.shade_smooth()

def bbox(o):
    vs = [o.matrix_world @ v.co for v in o.data.vertices]
    return [min(v[i] for v in vs) for i in range(3)], [max(v[i] for v in vs) for i in range(3)]

hb_min, hb_max = bbox(head)
HX = hb_max[0]; HTOP = hb_max[2]; HC = (hb_min[2] + hb_max[2]) / 2 + 0.03
front = [v.co for v in head.data.vertices if abs(v.co.x) < 0.12 and abs(v.co.z - HC) < 0.12]
FY = min(v.y for v in front)                          # front of the head

# ---------- bmesh part builder ----------
def new_obj(name, mats):
    me = bpy.data.meshes.new(name)
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    for m in mats: me.materials.append(M[m])
    return o

def add_ellipsoid(bm, center, size, mi, segs=(18, 12), rot=None):
    r = bmesh.ops.create_uvsphere(bm, u_segments=segs[0], v_segments=segs[1], radius=1.0)
    R = rot.to_matrix().to_4x4() if rot else Matrix()
    bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(center)) @ R @ Matrix.Diagonal((*size, 1)), verts=r['verts'])
    for f in {f for v in r['verts'] for f in v.link_faces}: f.material_index = mi

def add_lid(bm, center, r, mi, tilt):
    # heavy upper lid: a sphere slightly bigger than the eyeball, cut by a tilted plane, cap filled
    res = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=r)
    vs = res['verts']
    bmesh.ops.translate(bm, vec=Vector(center), verts=vs)
    n = Vector((tilt, -0.3, 1.0)).normalized(); co = Vector(center) + Vector((0, 0, 0.22 * r))
    kill = [v for v in vs if (v.co - co).dot(n) < 0]
    bmesh.ops.delete(bm, geom=kill, context='VERTS')
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)

def finish(o, bm):
    bm.to_mesh(o.data); bm.free(); o.data.shade_smooth()

# ---------- face (blue mask, sleepy lidded eyes, grey muzzle, wide blue lips) ----------
face = new_obj('Lofi_Face', ['Skin', 'SkinDark', 'Muzzle', 'EyeWhite', 'Pupil', 'Outline'])
bm = bmesh.new()
add_ellipsoid(bm, (0, FY + 0.07, HC + 0.04), (0.33, 0.13, 0.25), 0)        # blue mask (forehead + eye area)
add_ellipsoid(bm, (0, FY - 0.01, HC - 0.15), (0.27, 0.13, 0.15), 2)        # pale muzzle
add_ellipsoid(bm, (0, FY - 0.115, HC - 0.115), (0.26, 0.07, 0.052), 0)     # upper lip
add_ellipsoid(bm, (0, FY - 0.095, HC - 0.195), (0.21, 0.06, 0.044), 0)     # lower lip
add_ellipsoid(bm, (0, FY - 0.15, HC - 0.155), (0.22, 0.02, 0.012), 1)      # mouth line
add_ellipsoid(bm, (0, FY - 0.085, HC - 0.03), (0.05, 0.045, 0.035), 0)     # nose
EZ = HC + 0.06
for s in (1, -1):
    add_ellipsoid(bm, (s * 0.02, FY - 0.125, HC - 0.04), (0.013, 0.01, 0.01), 4, (8, 6))  # nostrils
    e = Vector((s * 0.12, FY - 0.035, EZ))
    add_ellipsoid(bm, e, (0.1, 0.09, 0.095), 3)                                           # eyeball
    add_ellipsoid(bm, e + Vector((0.035, -0.075, -0.025)), (0.05, 0.024, 0.052), 4, (12, 8))  # pupil, glancing sideways
    add_ellipsoid(bm, (s * (HX - 0.03), 0.02, HC), (0.07, 0.11, 0.13), 0)                 # ear
    add_ellipsoid(bm, (s * (HX + 0.01), 0.0, HC), (0.03, 0.07, 0.085), 1)                 # inner ear
finish(face, bm)
lids = new_obj('Lofi_Lids', ['Skin', 'Outline'])
bm = bmesh.new()
for s in (1, -1):
    add_lid(bm, (s * 0.12, FY - 0.035, EZ + 0.005), 0.108, 0, 0.0)   # level lids: sleepy, not angry
finish(lids, bm)

# ---------- hands (gripping the sled rails) and feet (soles forward, big toes) ----------
def hand(bm, wrist, s):
    if GRIP:  # wrap the steering-wheel rim: palm on the rim, fingers curling round its far side
        ax = Vector(GRIP['axis']).normalized()                 # column axis, pointing at the driver
        c = Vector(GRIP['center']) + Vector((s * GRIP['radius'], 0, 0))
        t = ax.cross(Vector((1, 0, 0))).normalized()           # rim tangent at the grip point
        add_ellipsoid(bm, c + ax * 0.05, (0.12, 0.13, 0.11), 0)
        for j in range(4):
            add_ellipsoid(bm, c - ax * 0.06 + t * (-0.08 + j * 0.055) + Vector((-s * 0.02, 0, 0)), (0.05, 0.045, 0.045), 0, (10, 8))
        add_ellipsoid(bm, c + ax * 0.02 + Vector((-s * 0.1, 0, 0)), (0.05, 0.045, 0.05), 0, (10, 8))
        return
    c = Vector(wrist) + Vector((s * 0.02, -0.12, -0.12))
    add_ellipsoid(bm, c, (0.12, 0.15, 0.11), 0)
    for j in range(4):
        add_ellipsoid(bm, c + Vector((s * 0.09, -0.09 + j * 0.06, -0.08)), (0.05, 0.035, 0.06), 0, (10, 8))
    add_ellipsoid(bm, c + Vector((-s * 0.09, -0.08, -0.03)), (0.045, 0.06, 0.045), 0, (10, 8))

def foot(bm, ankle, s):
    c = Vector(ankle) + Vector((0, -0.12, 0.08))
    add_ellipsoid(bm, c, (0.16, 0.1, 0.25), 0)
    for j in range(4):
        add_ellipsoid(bm, c + Vector((-0.1 + j * 0.065, -0.01, 0.25 - abs(j - 1.5) * 0.02)), (0.042, 0.05, 0.05), 0, (10, 8))

limbs = new_obj('Lofi_HandsFeet', ['Skin', 'Outline'])
bm = bmesh.new()
hand(bm, L['wrist'], 1)
for s in (1, -1): foot(bm, mx(L['ankle'], s), s)
finish(limbs, bm)
handR = new_obj('Lofi_ArmR_Hand', ['Skin', 'Outline'])
bm = bmesh.new(); hand(bm, mx(L['wrist'], -1), -1); finish(handR, bm)

# ---------- fur tufts (the jagged edges from the reference) ----------
def spikes(name, items):
    o = new_obj(name, ['Fur', 'Outline'])
    bm = bmesh.new()
    for pos, d, r, h in items:
        res = bmesh.ops.create_cone(bm, cap_ends=True, segments=5, radius1=r, radius2=0.0, depth=h)
        q = Vector((0, 0, 1)).rotation_difference(Vector(d).normalized())
        T = Matrix.Translation(Vector(pos) + Vector(d).normalized() * (h / 2 - 0.03)) @ q.to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=T, verts=res['verts'])
    finish(o, bm)
    return o

def ring(center, axis, radius, n, outward, r, h, jitter=0.25):
    axis = Vector(axis).normalized()
    u = axis.orthogonal().normalized(); v = axis.cross(u)
    out = []
    for k in range(n):
        a = k / n * math.tau + random.uniform(-jitter, jitter) / n * 6
        rad = u * math.cos(a) + v * math.sin(a)
        out.append((Vector(center) + rad * radius, axis * outward + rad * 0.55, r, h * random.uniform(0.8, 1.2)))
    return out

body_tufts = []
for s in (1, -1):
    a = Vector(mx(L['ankle'], s)); k = Vector(mx(L['knee'], s))
    body_tufts += ring(a + (k - a).normalized() * 0.06, a - k, 0.2, 9, 1.0, 0.06, 0.17)
w = Vector(L['wrist']); e = Vector(L['elbow'])
body_tufts += ring(w + (e - w).normalized() * 0.04, w - e, 0.19, 8, 1.0, 0.06, 0.16)
# shaggy surface tufts hanging downward (short and fat, lying close to the surface)
nverts = len(body.data.vertices)
for i in random.sample(range(nverts), 0):
    vt = body.data.vertices[i]
    if vt.co.z < 0.15 or vt.normal.z > 0.5: continue
    n = Vector(vt.normal)
    body_tufts.append((vt.co - n * 0.03, n * 0.45 + Vector((0, 0, -1.0)), 0.065, random.uniform(0.09, 0.13)))
tuft_body = spikes('Lofi_Tufts', body_tufts)

we = Vector(mx(L['wrist'], -1)); ee = Vector(mx(L['elbow'], -1))
arm_tufts = ring(we + (ee - we).normalized() * 0.04, we - ee, 0.19, 8, 1.0, 0.06, 0.16)
for i in random.sample(range(len(armR.data.vertices)), 0):
    vt = armR.data.vertices[i]; n = Vector(vt.normal)
    if n.z > 0.5: continue
    arm_tufts.append((vt.co - n * 0.03, n * 0.45 + Vector((0, 0, -1.0)), 0.065, random.uniform(0.09, 0.13)))
tuft_arm = spikes('Lofi_ArmR_Tufts', arm_tufts)

head_tufts = []
RX, RZ = HX * 0.98, (HTOP - hb_min[2]) * 0.5
for k in range(30):  # ruff framing the face: short jagged locks, longer beard at the bottom
    a = k / 30 * math.tau
    lower = math.sin(a) < -0.2
    p = Vector((math.cos(a) * RX * 0.92, FY + 0.16, HC - 0.04 + math.sin(a) * RZ * 0.92))
    d = Vector((math.cos(a), -0.25, math.sin(a) - 0.6))
    head_tufts.append((p, d, 0.06, random.uniform(0.09, 0.13) * (1.4 if lower else 1.0)))
for k in range(10):  # messy tuft on top
    x = random.uniform(-0.18, 0.18); y = random.uniform(-0.18, 0.12)
    head_tufts.append(((x, y, HTOP - 0.06), (x * 2.5 + random.uniform(-0.3, 0.3), y * 1.5, 1.0), 0.055, random.uniform(0.11, 0.18)))
for k in range(26):  # shaggy locks over the back of the head and nape (the view the chase camera sees)
    a = random.uniform(0.15, math.pi - 0.15); el = random.uniform(-0.9, 0.7)
    n = Vector((math.cos(a) * math.cos(el) * 0.95, math.sin(a) * math.cos(el), math.sin(el))).normalized()
    p = Vector((n.x * HX * 0.9, 0.04 + n.y * HX * 0.88, HC + n.z * RZ * 0.9))
    head_tufts.append((p, n * 0.5 + Vector((0, 0.15, -1.0)), 0.07, random.uniform(0.1, 0.16)))
tuft_head = spikes('Lofi_Head_Tufts', head_tufts)

# ---------- modifiers: shaggy displacement, budget decimate, inverted-hull outline ----------
tex = bpy.data.textures.new('FurNoise', 'CLOUDS'); tex.noise_scale = 0.07; tex.noise_depth = 2
tex_fine = bpy.data.textures.new('FurNoiseFine', 'CLOUDS'); tex_fine.noise_scale = 0.025; tex_fine.noise_depth = 1
def outline(o, t):
    m = o.modifiers.new('Outline', 'SOLIDIFY')
    m.thickness = t; m.offset = 1.0; m.use_flip_normals = True; m.use_rim = False; m.material_offset = 10
for o in (body, armR, head):
    d = o.modifiers.new('Shag', 'DISPLACE'); d.texture = tex; d.strength = 0.05; d.texture_coords = 'GLOBAL'
    d2 = o.modifiers.new('ShagFine', 'DISPLACE'); d2.texture = tex_fine; d2.strength = 0.035; d2.texture_coords = 'GLOBAL'
    dc = o.modifiers.new('Budget', 'DECIMATE'); dc.ratio = 0.45
    outline(o, 0.024)
for o in (tuft_body, tuft_arm, tuft_head, limbs, handR): outline(o, 0.018)
outline(face, 0.012); outline(lids, 0.012)

# ---------- hierarchy: root, head pivot at neck, right arm pivot at shoulder ----------
def empty(name, loc, parent=None):
    e = bpy.data.objects.new(name, None); e.location = loc; scene.collection.objects.link(e)
    if parent: e.parent = parent
    return e
root = empty('Lofi', (0, 0, 0))
head_pivot = empty('Lofi_Head', (0, 0.05, 1.5), root)
arm_pivot = empty('Lofi_ArmR', mx(L['shoulder'], -1), root)
bpy.context.view_layer.update()
def parent(o, p):
    o.parent = p; o.matrix_parent_inverse = p.matrix_world.inverted()
for o in (body, limbs, tuft_body): parent(o, root)
for o in (head, face, lids, tuft_head): parent(o, head_pivot)
for o in (armR, handR, tuft_arm): parent(o, arm_pivot)

# ---------- stats ----------
dg = bpy.context.evaluated_depsgraph_get()
tris = 0
for o in scene.objects:
    if o.type == 'MESH':
        me = o.evaluated_get(dg).to_mesh(); me.calc_loop_triangles(); tris += len(me.loop_triangles); o.evaluated_get(dg).to_mesh_clear()
stats = {'tris': tris, 'head_bbox': [hb_min, hb_max], 'FY': FY, 'body_bbox': bbox(body)}

if NO_EXPORT:
    raise SystemExit  # caller (kart_build.py) catches this and carries on with the built scene

# ---------- preview renders (Workbench, backface culling shows the outline) ----------
scene.render.engine = 'BLENDER_WORKBENCH'
sh = scene.display.shading
sh.light = 'FLAT'; sh.color_type = 'MATERIAL'; sh.show_backface_culling = True
try: sh.show_cavity = True; sh.cavity_type = 'WORLD'
except Exception: pass
try: sh.show_shadows = True
except Exception: pass
world = bpy.data.worlds.new('W'); world.color = lin('#F7F3EA'); scene.world = world
scene.render.resolution_x = scene.render.resolution_y = 720
scene.render.film_transparent = False
cam_data = bpy.data.cameras.new('Cam'); cam = bpy.data.objects.new('Cam', cam_data)
scene.collection.objects.link(cam); scene.camera = cam
views = {
    'front34': ((2.9, -4.4, 2.3), (0, -0.45, 1.05), 40),
    'side': ((5.2, -0.45, 1.3), (0, -0.45, 1.05), 40),
    'back34': ((-2.9, 4.0, 2.6), (0, -0.3, 1.05), 40),
    'face': ((0.55, -2.3, 2.05), (0, -0.3, 1.85), 50),
}
for name, (loc, tgt, lens) in views.items():
    cam.location = loc; cam_data.lens = lens
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = f'{RENDER_DIR}/{name}.png'
    bpy.ops.render.render(write_still=True)
bpy.data.objects.remove(cam)

# ---------- export ----------
bpy.ops.export_scene.gltf(filepath=GLB_PATH, export_format='GLB', export_apply=True, export_yup=True)
stats['glb'] = GLB_PATH
print('LOFI_STATS ' + json.dumps(stats))
