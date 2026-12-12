"""A yeti driving any downloaded kart: one script, a config per kart (KARTS below).
Run: blender -b --factory-startup --python any_kart_build.py -- <kart id> <source .glb> <render_dir> <out.glb>

Sources (all modified: rescaled, parts merged by material, wheels and steering split out as rigid parts, decimated,
textures shrunk or flattened to colours, black outline shell added):
  red   "Modular Go-kart" by Jungle Jim, CC BY 4.0      https://sketchfab.com/3d-models/modular-go-kart-35ed6acb8016410d9b2a32d41ef2ca54
  blue  "Cartoonish Go-Kart" by CaptCaviness, CC BY 4.0 https://sketchfab.com/3d-models/cartoonish-go-kart-cb5b6546a26d48cd8c80320c11d24737
  frame "Go-Kart" by oliogam, CC BY 4.0                 https://sketchfab.com/3d-models/go-kart-d604075bcac04c83ad5eeee208e587e0
  candy, donut, berry, choc, mint: "Sugar rush karts | Storybook" by Razy, CC BY 4.0. The file holds five karts side by side;
        each config keeps one kart's parts (by name) and adds a steering wheel.
        https://sketchfab.com/3d-models/sugar-rush-karts-storybook-05cffff8f28b4d18965b5b7e0e3b05f3
  vespa "Vespa-Kart" by Lux87, Sketchfab Standard licence (NOT for redistribution in a public repository)
        https://sketchfab.com/3d-models/vespa-kart-4e56a4acd32d4d27bd61611c5d475892

Config points are in the source model's coordinates after glTF import (Blender Z up). The yeti faces -Y, his right is -X.
"""
import bpy, bmesh, sys, os, json, math, re
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:]
KID, KART_SRC, RENDER_DIR, OUT = argv

KARTS = {
    'red': dict(K=2.15, rot=0, seat=(0, 0.20, 0.29), steer=(0, -0.19, 0.555), axis=(0, 0.94, 0.35), r=0.15,
                wheels=[((0.51, -0.36, 0.19), 0.185, 0.12), ((-0.51, -0.36, 0.19), 0.185, 0.12),
                        ((0.51, 0.64, 0.22), 0.215, 0.12), ((-0.51, 0.64, 0.22), 0.215, 0.12)],
                tex='flat', decimate=0.16),
    'blue': dict(K=2.1, rot=0, seat=(0, -0.30, 0.43), steer=(0, -0.72, 0.62), axis=(0, 0.92, 0.39), r=0.19,
                 wheels=[((0.39, -0.82, 0.14), 0.175, 0.2), ((-0.41, -0.82, 0.14), 0.175, 0.2),
                         ((0.505, 0.14, 0.19), 0.21, 0.26), ((-0.525, 0.14, 0.19), 0.21, 0.26)],
                 tex=512, decimate=1.0),
    'frame': dict(K=1.18, rot=180, seat=(0, -0.45, -0.10), steer=(0, 0.28, 0.37), axis=(0, -0.26, 0.96), r=0.21,
                  wheels=[((0.91, -1.02, -0.32), 0.25, 0.16), ((-0.91, -1.02, -0.32), 0.25, 0.16),
                          ((0.895, 0.79, -0.34), 0.23, 0.15), ((-0.89, 0.79, -0.34), 0.23, 0.15)],
                  tex='flat', decimate=0.3, colors={'Body.001': '#43c463', '08___Default': '#1c1f24'}),
    'vespa': dict(K=1.85, rot=0, seat=(0, 0.17, 0.20), steer=(0, -0.16, 0.68), axis=(0, 0.35, 0.94), r=0.30,
                  wheels=[((0.40, -0.59, 0.13), 0.135, 0.12), ((-0.40, -0.59, 0.13), 0.135, 0.12),
                          ((0.0, 1.00, 0.28), 0.28, 0.18)],
                  tex=512, decimate=0.4),
    'candy': dict(K=1.75, rot=0, seat=(0, 0.12, -0.03), steer=(0, -0.30, 0.24), axis=(0, 0.94, 0.35), r=0.14,
                  wheels=[((0.3875, -0.5955, -0.106), 0.155, 0.09), ((-0.3875, -0.5955, -0.106), 0.155, 0.09),
                          ((0.4875, 0.6525, 0.0), 0.258, 0.13), ((-0.4875, 0.6525, 0.0), 0.258, 0.13)],
                  tex=512, decimate=1.0, keep=r'^(Base|BL|BR|FL|FR|Spoiler)\.002_', add_wheel='#e8eef5'),
    'donut': dict(K=1.5, rot=0, seat=(-2.915, -0.20, -0.05), steer=(-2.915, -0.55, 0.22), axis=(0, 0.94, 0.35), r=0.16,
                  wheels=[((-2.482, -0.7415, -0.1095), 0.187, 0.10), ((-3.3485, -0.7375, -0.109), 0.187, 0.10),
                          ((-2.4105, 0.2855, -0.0045), 0.294, 0.14), ((-3.4005, 0.286, -0.0045), 0.294, 0.14)],
                  tex=512, decimate=1.0, keep=r'^(Base|BL|BR|FL|FR|Spoiler)_', add_wheel='#f6e7c8'),
    'berry': dict(K=1.85, rot=0, seat=(-1.459, 0.15, 0.0), steer=(-1.459, -0.20, 0.22), axis=(0, 0.94, 0.35), r=0.13,
                  wheels=[((-1.119, -0.84, -0.089), 0.154, 0.12), ((-1.799, -0.84, -0.089), 0.154, 0.12),
                          ((-1.02, 0.582, -0.0125), 0.2305, 0.17), ((-1.898, 0.582, -0.0125), 0.2305, 0.17)],
                  tex=512, decimate=1.0, keep=r'^(Base|BL|BR|FL|FR|Spoiler)\.001_', add_wheel='#fff1f6'),
    'choc': dict(K=1.35, rot=0, seat=(1.871, 0.05, 0.02), steer=(1.871, -0.32, 0.30), axis=(0, 0.94, 0.35), r=0.18,
                 wheels=[((2.29, -0.744, -0.055), 0.239, 0.11), ((1.4515, -0.744, -0.055), 0.239, 0.11),
                         ((2.8295, 0.199, 0.038), 0.335, 0.15), ((0.9115, 0.199, 0.038), 0.335, 0.15)],
                 tex=512, decimate=1.0, keep=r'^(Base|BL|BR|FL|FR|Spoiler)\.003_', add_wheel='#f3e3c3'),
    'mint': dict(K=1.45, rot=0, seat=(3.975, -0.02, -0.05), steer=(3.975, -0.40, 0.22), axis=(0, 0.94, 0.35), r=0.17,
                 wheels=[((4.309, -0.726, -0.074), 0.165, 0.13), ((3.641, -0.726, -0.074), 0.165, 0.13),
                         ((4.553, 0.2135, 0.068), 0.306, 0.22), ((3.397, 0.2135, 0.068), 0.306, 0.22)],
                 tex=512, decimate=1.0, keep=r'^(Base|BL|BR|FL|FR|Spoiler)\.004_', add_wheel='#fbe2ec'),
}
C = KARTS[KID]
K = C['K']
ROT = Matrix.Rotation(math.radians(C['rot']), 3, 'Z')
seat, steer = ROT @ Vector(C['seat']), ROT @ Vector(C['steer'])
d = (steer - seat) * K                                  # seat -> steering wheel, yeti units
sy = min(0.05, -0.82 - d.y)                             # keep the wheel clear of the yeti's belly
OFF = Vector((0, sy, 0.1)) - seat * K
T_KART = Matrix.Translation(OFF) @ Matrix.Diagonal((K, K, K, 1)) @ ROT.to_4x4()
def to_lofi(p): return T_KART @ Vector(p)

gc = to_lofi(C['steer'])
steer_axis = (ROT @ Vector(C['axis'])).normalized()
R = C['r'] * K
wrist = Vector((R + 0.12, gc.y + 0.18, gc.z + 0.09))
elbow = Vector((max(0.66, wrist.x + 0.25), (0.12 + wrist.y) / 2, (1.30 + wrist.z) / 2 - 0.1))
POSE = {'elbow': list(elbow), 'wrist': list(wrist), 'knee': (0.42, -0.62, 0.58), 'ankle': (0.34, -1.10, 0.24),
        'grip': {'center': list(gc), 'axis': list(steer_axis), 'radius': R}}
os.environ['LOFI_POSE'] = json.dumps(POSE)
os.environ['LOFI_NO_EXPORT'] = '1'
g = {'__name__': '__main__', '__file__': os.path.join(HERE, 'lofi_build.py')}
try:
    exec(compile(open(g['__file__']).read(), g['__file__'], 'exec'), g)
except SystemExit:
    pass
scene = bpy.context.scene
M = g['M']; lofi_root = g['root']

before_mats = set(bpy.data.materials)
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=KART_SRC)
imported = [o for o in bpy.data.objects if o not in before]
bpy.context.view_layer.update()

# ---------- materials: textured (shrunk) or flat colour (texture averaged), always opaque and matte ----------
def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)
def base_image(m):
    if not m or not m.use_nodes: return None, None
    bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf: return None, None
    inp = bsdf.inputs['Base Color']
    stack = [l.from_node for l in inp.links]
    while stack:
        n = stack.pop()
        if n.type == 'TEX_IMAGE' and n.image: return n.image, inp.default_value
        for i in n.inputs: stack += [l.from_node for l in i.links]
    return None, inp.default_value
NEWMAT = {}
def convert(m):
    key = m.name if m else '-'
    if key in NEWMAT: return NEWMAT[key]
    img, col = base_image(m)
    nm = bpy.data.materials.new(f'K{KID}_{len(NEWMAT)}'); nm.use_nodes = True; nm.use_backface_culling = True
    b = nm.node_tree.nodes['Principled BSDF']; b.inputs['Roughness'].default_value = 1; b.inputs['Metallic'].default_value = 0
    over = C.get('colors', {}).get(key.split('.')[0] if key not in C.get('colors', {}) else key)
    if over:
        rgb = lin(over)
    elif img is not None and C['tex'] != 'flat':
        if max(img.size) > C['tex']:
            s = C['tex'] / max(img.size); img.scale(max(1, int(img.size[0] * s)), max(1, int(img.size[1] * s)))
        t = nm.node_tree.nodes.new('ShaderNodeTexImage'); t.image = img
        nm.node_tree.links.new(t.outputs['Color'], b.inputs['Base Color'])
        rgb = None
    elif img is not None:
        px = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32); img.pixels.foreach_get(px)
        px = px.reshape(-1, 4)[::7]
        rgb = tuple(float(v) for v in px[:, :3].mean(axis=0))
        if col is not None: rgb = tuple(a * c for a, c in zip(rgb, col[:3]))
    else:
        rgb = tuple(col[:3]) if col is not None else (0.5, 0.5, 0.5)
    if rgb is not None:
        b.inputs['Base Color'].default_value = (*rgb, 1); nm.diffuse_color = (*rgb, 1)
    NEWMAT[key] = nm
    return nm

# ---------- split every mesh into loose islands; wheels and the steering wheel are the islands inside their volume ----------
WHEELS = [(ROT @ Vector(c), r, hw) for c, r, hw in C['wheels']]
SC, SR = steer, C['r'] * 1.3
groups = {}
def island_group(mn, mx):
    for i, (c, r, hw) in enumerate(WHEELS):
        if (mn.x >= c.x - hw and mx.x <= c.x + hw and mn.y >= c.y - r * 1.15 and mx.y <= c.y + r * 1.15
                and mn.z >= c.z - r * 1.15 and mx.z <= c.z + r * 1.15):
            return i
    if all(abs(a - b) <= SR for v in (mn, mx) for a, b in zip(v, SC)): return 'steer'
    return 'body'

for o in imported:
    if o.type != 'MESH': continue
    if C.get('keep') and not re.match(C['keep'], o.name): continue     # the source holds several karts side by side
    me = o.data.copy(); me.transform(ROT.to_4x4() @ o.matrix_world)
    if o.matrix_world.determinant() < 0: me.flip_normals()
    bm = bmesh.new(); bm.from_mesh(me)
    bm.verts.ensure_lookup_table(); seen = set(); tag = {}
    for v in bm.verts:
        if v.index in seen: continue
        stack = [v]; seen.add(v.index); vs = []
        while stack:
            a = stack.pop(); vs.append(a)
            for e in a.link_edges:
                b2 = e.other_vert(a)
                if b2.index not in seen: seen.add(b2.index); stack.append(b2)
        mn = Vector((min(p.co.x for p in vs), min(p.co.y for p in vs), min(p.co.z for p in vs)))
        mx = Vector((max(p.co.x for p in vs), max(p.co.y for p in vs), max(p.co.z for p in vs)))
        grp = island_group(mn, mx)
        for p in vs: tag[p.index] = grp
    for grp in set(tag.values()):
        sub = bm.copy()
        sub.verts.ensure_lookup_table()
        bmesh.ops.delete(sub, geom=[v for v in sub.verts if tag[v.index] != grp], context='VERTS')
        if not sub.faces: sub.free(); continue
        part = bpy.data.meshes.new('part'); sub.to_mesh(part); sub.free()
        for i, m in enumerate(me.materials): part.materials.append(convert(m))
        if not me.materials: part.materials.append(convert(None))
        groups.setdefault(grp, []).append(part)
    bm.free(); bpy.data.meshes.remove(me)

if C.get('add_wheel') and 'steer' not in groups:
    # this kart has no steering wheel of its own: a candy-white rim with three spokes, facing the driver
    bm = bmesh.new()
    tor = bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=C['r'], radius2=C['r'], depth=0.035)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if (v.co.x ** 2 + v.co.y ** 2) < (C['r'] * 0.72) ** 2], context='VERTS')
    for a in (90, 210, 330):
        sp = bmesh.ops.create_cube(bm, size=1)['verts']
        bmesh.ops.scale(bm, vec=(C['r'] * 0.95, 0.03, 0.02), verts=sp)
        bmesh.ops.translate(bm, vec=(C['r'] * 0.47, 0, 0), verts=sp)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(a), 3, 'Z'), verts=sp)
    up = Vector((0, 0, 1)); q = up.rotation_difference(ROT @ Vector(C['axis']))
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=q.to_matrix(), verts=bm.verts)
    bmesh.ops.translate(bm, vec=steer, verts=bm.verts)
    wm = bpy.data.materials.new(f'K{KID}_wheel'); wm.use_nodes = True
    wb = wm.node_tree.nodes['Principled BSDF']; wb.inputs['Base Color'].default_value = (*lin(C['add_wheel']), 1); wb.inputs['Roughness'].default_value = 1
    part = bpy.data.meshes.new('part'); bm.to_mesh(part); bm.free(); part.materials.append(wm)
    groups['steer'] = [part]

def merge(name, parts, pivot=None):
    mats = []
    bm = bmesh.new()
    for p in parts:
        remap = []
        for m in p.materials:
            if m not in mats: mats.append(m)
            remap.append(mats.index(m))
        for poly in p.polygons: poly.material_index = remap[poly.material_index] if remap else 0
        bm.from_mesh(p)
    out = bpy.data.meshes.new(name); bm.to_mesh(out); bm.free()
    out.transform(Matrix.Translation(OFF) @ Matrix.Diagonal((K, K, K, 1)))   # ROT is already applied
    for m in mats: out.materials.append(m)
    out.materials.append(M['Outline'])
    ob = bpy.data.objects.new(name, out); scene.collection.objects.link(ob)
    if pivot is not None:
        out.transform(Matrix.Translation(-pivot)); ob.location = pivot
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.remove_doubles(threshold=0.0005); bpy.ops.object.mode_set(mode='OBJECT')
    if C['decimate'] < 1 and len(out.polygons) > 300:
        dm = ob.modifiers.new('Dec', 'DECIMATE'); dm.ratio = C['decimate']; dm.use_collapse_triangulate = True
    out.shade_smooth()
    mod = ob.modifiers.new('Outline', 'SOLIDIFY')
    mod.thickness = 0.018; mod.offset = 1.0; mod.use_flip_normals = True; mod.use_rim = False; mod.material_offset = 10
    return ob

kart_root = bpy.data.objects.new('Kart', None); scene.collection.objects.link(kart_root)
info = {}
for grp, parts in groups.items():
    if grp == 'body':
        ob = merge('Kart_Body', parts)
    elif grp == 'steer':
        ob = merge('Kart_Steer', parts, gc.copy())
        ob['axis'] = [round(steer_axis.x, 5), round(steer_axis.z, 5), round(-steer_axis.y, 5)]   # glTF is Y up
    else:
        c, r, hw = WHEELS[grp]
        piv = OFF + c * K
        name = 'Kart_Wheel_' + ('F' if piv.y < OFF.y + seat.y * K else 'R') + ('L' if piv.x >= 0 else 'R')
        if bpy.data.objects.get(name): name += 'x'
        ob = merge(name, parts, piv)
        ob['radius'] = round(r * K, 4)
    ob.parent = kart_root
    info[ob.name] = len(parts)
for o in imported: bpy.data.objects.remove(o)
for m in list(bpy.data.materials):
    if m in before_mats or m.name.startswith(f'K{KID}_') or m.users: continue
    bpy.data.materials.remove(m)

ground = min(OFF.z + c.z * K - r * K for c, r, hw in WHEELS)
rig = bpy.data.objects.new('Rig', None); scene.collection.objects.link(rig)
rig.location = (0, 0, -ground)
lofi_root.parent = rig; kart_root.parent = rig
bpy.context.view_layer.update()

# ---------- renders ----------
scene.render.engine = 'BLENDER_EEVEE'
w = bpy.data.worlds.new('W'); w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (0.85, 0.88, 0.92, 1); bg.inputs[1].default_value = 1.6
scene.world = w
sun = bpy.data.objects.new('Sun', bpy.data.lights.new('Sun', 'SUN')); sun.data.energy = 3.5
sun.rotation_euler = (0.7, 0.2, 0.9); scene.collection.objects.link(sun)
scene.render.resolution_x = 700; scene.render.resolution_y = 520
cd = bpy.data.cameras.new('Cam'); cam = bpy.data.objects.new('Cam', cd); scene.collection.objects.link(cam); scene.camera = cam
ctr = Vector((0, -0.2, 1.0))
for k, loc in {'front34': (4.2, -6.0, 3.0), 'side': (7.5, -0.2, 1.4), 'chase': (0, 8.5, 4.2)}.items():
    cam.location = loc; cd.lens = 45
    cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = os.path.join(RENDER_DIR, f'{KID}_{k}.png'); bpy.ops.render.render(write_still=True)
for o in (cam, sun): bpy.data.objects.remove(o)

bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_apply=True, export_yup=True, export_extras=True,
                          export_image_format='JPEG' if C['tex'] != 'flat' else 'AUTO', export_jpeg_quality=82)
dg = bpy.context.evaluated_depsgraph_get(); tris = 0
for o in scene.objects:
    if o.type == 'MESH':
        e = o.evaluated_get(dg); me = e.to_mesh(); me.calc_loop_triangles(); tris += len(me.loop_triangles); e.to_mesh_clear()
print('KART_BUILD ' + json.dumps({'kart': KID, 'tris': tris, 'parts': info, 'ground': round(ground, 3), 'grip': [round(v, 3) for v in gc],
                                  'mb': round(os.path.getsize(OUT) / 1e6, 2)}))
