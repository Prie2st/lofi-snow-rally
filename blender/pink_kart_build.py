"""A yeti driving the pink race kart (Mochi's ride). The game recolours the yeti's fur and skin for Mochi.
Run: blender -b --factory-startup --python pink_kart_build.py -- <race_kart_pink_style.glb> <render_dir> <out.glb>

Kart model: "Race Kart Pink Style" by Zackery S
(https://sketchfab.com/3d-models/race-kart-pink-style-64054549b90340c28acb0f860410b373), CC BY 4.0.
Changes: scaled 0.36x, wheels and steering wheel split out as rigid parts, materials merged by colour, black outline shell added.
"""
import bpy, bmesh, sys, os, json, math
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:]
KART_SRC, RENDER_DIR, OUT = argv

# kart faces -X, its right side is +Y. Lofi faces -Y, his right is -X: rotate +90 deg about Z.
K = 0.36
SEAT = Vector((0.9, 0.39, 2.5))          # top of the seat cushion, kart units
OFF = Vector((0, 0.05, 0.1)) - (Matrix.Rotation(math.pi / 2, 3, 'Z') @ SEAT) * K
T_KART = Matrix.Translation(OFF) @ Matrix.Diagonal((K, K, K, 1)) @ Matrix.Rotation(math.pi / 2, 4, 'Z')
def to_lofi(p): return T_KART @ Vector(p)

STEER_C = Vector((-1.68, 0.39, 4.2))
steer_axis = (T_KART.to_3x3() @ Vector((0.91, 0, 0.41))).normalized()
POSE = {
    'elbow': (0.66, -0.30, 0.95), 'wrist': (0.36, -0.70, 0.80),
    'knee': (0.42, -0.62, 0.58), 'ankle': (0.34, -1.10, 0.24),
    'grip': {'center': list(to_lofi(STEER_C)), 'axis': list(steer_axis), 'radius': 0.67 * K},
}
os.environ['LOFI_POSE'] = json.dumps(POSE)
os.environ['LOFI_NO_EXPORT'] = '1'
g = {'__name__': '__main__', '__file__': os.path.join(HERE, 'lofi_build.py')}
try:
    exec(compile(open(g['__file__']).read(), g['__file__'], 'exec'), g)
except SystemExit:
    pass
scene = bpy.context.scene
M = g['M']; lofi_root = g['root']

before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=KART_SRC)
imported = [o for o in bpy.data.objects if o not in before]
bpy.context.view_layer.update()

# one material per colour (the source repeats each colour per wheel group)
COL = {'Seat_color': '#DE54FF', 'svgBlinn1': '#FFFFFF', 'Donot_color': '#B5478A', 'Gray_black': '#1A1A1D',
       'rims': '#FF2FBD', 'light': '#FFE27A', 'lambert1': '#808080'}
def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)
PM = {}
for key, hexc in COL.items():
    m = bpy.data.materials.new('Pink_' + key); m.diffuse_color = (*lin(hexc), 1); m.use_backface_culling = True
    m.use_nodes = True; m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*lin(hexc), 1)
    PM[key] = m
def pick(mname):
    for key in COL:
        if mname.endswith(key): return PM[key]
    return PM['lambert1']

WHEELS = {'Kart_Wheel_FL': Vector((-1.49, -2.28, 1.61)), 'Kart_Wheel_FR': Vector((-1.49, 3.06, 1.61)),
          'Kart_Wheel_RL': Vector((2.99, -2.28, 1.83)), 'Kart_Wheel_RR': Vector((2.99, 3.15, 1.83))}
STEER_PARTS = ('pTorus3', 'pCube4', 'pCylinder13')

groups = {n: [] for n in list(WHEELS) + ['Kart_Steer', 'Kart_Body']}
for o in imported:
    if o.type != 'MESH': continue
    chain, p = [], o
    while p: chain.append(p.name); p = p.parent
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    ctr = sum(bb, Vector()) / 8
    if any(':Go_cart' in n for n in chain):          # the four wheel groups
        name = min(WHEELS, key=lambda w: (WHEELS[w] - ctr).length)
    elif any(n.split('|')[0].startswith(STEER_PARTS) or ('pasted__' + s) in n for n in chain for s in ('pCube4',)) and ctr.z > 3.5 and ctr.x < -1.2:
        name = 'Kart_Steer'
    else:
        name = 'Kart_Body'
    groups[name].append(o)

def merge(name, objs, pivot=None):
    bm = bmesh.new(); mats = []
    for o in objs:
        me = o.data.copy(); me.transform(o.matrix_world)
        if o.matrix_world.determinant() < 0: me.flip_normals()   # mirrored copies would turn inside-out
        idx_map = []
        for m in me.materials:
            pm = pick(m.name if m else 'lambert1')
            if pm not in mats: mats.append(pm)
            idx_map.append(mats.index(pm))
        for p in me.polygons:
            p.material_index = idx_map[p.material_index] if idx_map else 0
        tmp = bmesh.new(); tmp.from_mesh(me)
        me2 = bpy.data.meshes.new('tmp'); tmp.to_mesh(me2); tmp.free()
        bm.from_mesh(me2)
    out = bpy.data.meshes.new(name); bm.to_mesh(out); bm.free()
    out.transform(T_KART)
    for m in mats: out.materials.append(m)
    out.materials.append(M['Outline'])
    ob = bpy.data.objects.new(name, out); scene.collection.objects.link(ob)
    if pivot is not None:
        out.transform(Matrix.Translation(-pivot)); ob.location = pivot
    out.shade_smooth()
    mod = ob.modifiers.new('Outline', 'SOLIDIFY')
    mod.thickness = 0.02; mod.offset = 1.0; mod.use_flip_normals = True; mod.use_rim = False; mod.material_offset = 10
    return ob

kart_root = bpy.data.objects.new('Kart', None); scene.collection.objects.link(kart_root)
parts = {}
for name, objs in groups.items():
    if not objs: print('MISSING', name); continue
    piv = to_lofi(WHEELS[name]) if name in WHEELS else to_lofi(STEER_C) if name == 'Kart_Steer' else None
    ob = merge(name, objs, piv)
    if name in WHEELS: ob['radius'] = round((1.11 if name.startswith('Kart_Wheel_R') else 0.99) * K, 4)
    if name == 'Kart_Steer': ob['axis'] = [round(steer_axis.x, 5), round(steer_axis.z, 5), round(-steer_axis.y, 5)]
    ob.parent = kart_root; parts[name] = ob
for o in imported: bpy.data.objects.remove(o)

ground = (T_KART @ Vector((0, 0, 0.62))).z
rig = bpy.data.objects.new('Rig', None); scene.collection.objects.link(rig)
rig.location = (0, 0, -ground)
lofi_root.parent = rig; kart_root.parent = rig
bpy.context.view_layer.update()

# renders
scene.render.engine = 'BLENDER_EEVEE'
w = bpy.data.worlds.new('W'); w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (0.85, 0.88, 0.92, 1); bg.inputs[1].default_value = 1.6
scene.world = w
sun = bpy.data.objects.new('Sun', bpy.data.lights.new('Sun', 'SUN')); sun.data.energy = 3.5
sun.rotation_euler = (0.7, 0.2, 0.9); scene.collection.objects.link(sun)
scene.render.resolution_x = 900; scene.render.resolution_y = 700
cd = bpy.data.cameras.new('Cam'); cam = bpy.data.objects.new('Cam', cd); scene.collection.objects.link(cam); scene.camera = cam
ctr = Vector((0, -0.2, 1.1))
for k, loc in {'pink_front34': (4.2, -6.0, 3.0), 'pink_side': (7.5, -0.2, 1.6), 'pink_chase': (0, 8.5, 4.2)}.items():
    cam.location = loc; cd.lens = 45
    cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = os.path.join(RENDER_DIR, k + '.png'); bpy.ops.render.render(write_still=True)
for o in (cam, sun): bpy.data.objects.remove(o)

bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_apply=True, export_yup=True, export_extras=True)
dg = bpy.context.evaluated_depsgraph_get(); tris = 0
for o in scene.objects:
    if o.type == 'MESH':
        e = o.evaluated_get(dg); me = e.to_mesh(); me.calc_loop_triangles(); tris += len(me.loop_triangles); e.to_mesh_clear()
print('PINK_BUILD ' + json.dumps({'tris': tris, 'parts': {n: len(v) for n, v in groups.items()}, 'ground': ground}))
