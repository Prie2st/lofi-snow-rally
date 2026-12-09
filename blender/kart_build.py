"""Lofi driving the MoustacheKart: one rig for the game.
Run: blender -b --factory-startup --python kart_build.py -- <kart.glb> <render_dir> <out.glb>

Kart model: "Golf Kart | DAE IGP | MoustacheKart" by Felicien Lebegge
(https://sketchfab.com/3d-models/golf-kart-dae-igp-moustachekart-4c961dfb4e9748539a18d2838d35d1a5), CC BY 4.0.
Changes: roof, roof posts and flag removed; split into rigid parts (body, 4 wheels, steering wheel);
scaled 1.35x; textures reduced to the base color at 512px; black outline shell added.
"""
import bpy, bmesh, sys, os, json, math
from mathutils import Vector, Matrix
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:]
KART_SRC, RENDER_DIR, OUT = argv

# ---- kart -> Lofi space: kart faces +X, Lofi faces -Y. Seat cushion (-0.2, 0, 0.3) lands under Lofi's pelvis.
K = 1.35
OFF = Vector((0, -0.22, -0.305))
T_KART = Matrix.Translation(OFF) @ Matrix.Diagonal((K, K, K, 1)) @ Matrix.Rotation(-math.pi / 2, 4, 'Z')
def to_lofi(p): return T_KART @ Vector(p)

wheel_c = to_lofi((0.15, 0, 0.74))
col_axis = (T_KART.to_3x3() @ (Vector((0.144, 0, 0.757)) - Vector((0.546, 0, 0.288)))).normalized()
POSE = {
    'elbow': (0.66, -0.02, 0.95), 'wrist': (0.32, -0.30, 0.80),
    'knee': (0.46, -0.86, 0.40), 'ankle': (0.44, -1.24, 0.24),
    'grip': {'center': list(wheel_c), 'axis': list(col_axis), 'radius': 0.152 * K},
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

# ---- import kart and bake its posed shape
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=KART_SRC)
imported = [o for o in bpy.data.objects if o not in before]
bpy.context.view_layer.update()
arm = next(o for o in imported if o.type == 'ARMATURE')
src = next(o for o in imported if o.type == 'MESH' and not o.name.startswith('Icosphere'))
kart_mats = list(src.data.materials)
dg = bpy.context.evaluated_depsgraph_get()
ev = src.evaluated_get(dg)
posed = bpy.data.meshes.new_from_object(ev)
posed.transform(ev.matrix_world)
names = {gr.index: gr.name for gr in src.vertex_groups}
dom = [names[max(v.groups, key=lambda x: x.weight).group] if v.groups else 'none' for v in src.data.vertices]
heads = {pb.name: arm.matrix_world @ pb.head for pb in arm.pose.bones}
tails = {pb.name: arm.matrix_world @ pb.tail for pb in arm.pose.bones}

# keep only the base color texture, at 512px
for m in kart_mats:
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    base_link = bsdf.inputs['Base Color'].links[0] if bsdf.inputs['Base Color'].links else None
    for n in list(nt.nodes):
        if n.type == 'TEX_IMAGE' and (not base_link or n != base_link.from_node):
            nt.nodes.remove(n)
    for name in ('Emission Color', 'Emission Strength'):
        if name in bsdf.inputs and bsdf.inputs[name].links:
            nt.links.remove(bsdf.inputs[name].links[0])
    if 'Emission Strength' in bsdf.inputs: bsdf.inputs['Emission Strength'].default_value = 0
    for n in nt.nodes:
        if n.type == 'NORMAL_MAP': nt.nodes.remove(n)
    if base_link and base_link.from_node.image:
        img = base_link.from_node.image
        if img.size[0] > 512: img.scale(512, 512)
    m.use_backface_culling = True

PARTS = {
    'Kart_Body': {'b_body_01', 'b_engine_05', 'none'},
    'Kart_Wheel_FL': {'b_wheel_LF_013'}, 'Kart_Wheel_FR': {'b_wheel_RF_014'},
    'Kart_Wheel_RL': {'b_wheel_LB_012'}, 'Kart_Wheel_RR': {'b_wheel_RB_011'},
    'Kart_Steer': {'b_steeringWheel_07'},
}
PIVOT = {'Kart_Wheel_FL': 'b_wheel_LF_013', 'Kart_Wheel_FR': 'b_wheel_RF_014',
         'Kart_Wheel_RL': 'b_wheel_LB_012', 'Kart_Wheel_RR': 'b_wheel_RB_011', 'Kart_Steer': 'b_steeringWheel_07'}

def gltf_dir(v):  # Blender (x, y, z) -> glTF/three (x, z, -y)
    return [round(v.x, 5), round(v.z, 5), round(-v.y, 5)]

kart_root = bpy.data.objects.new('Kart', None); scene.collection.objects.link(kart_root)
parts = {}
for name, groups in PARTS.items():
    bm = bmesh.new(); bm.from_mesh(posed)
    vd = [dom[v.index] for v in bm.verts]
    kill = []
    for f in bm.faces:
        votes = Counter(vd[v.index] in groups for v in f.verts)
        if votes[True] <= votes[False]: kill.append(f)
        elif name == 'Kart_Body' and all(v.co.z > 1.0 for v in f.verts): kill.append(f)  # roof, posts, flag top
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    if name == 'Kart_Body':  # roof posts: drop every separate piece that still reaches up toward the roof
        bm.faces.ensure_lookup_table()
        seen, drop = set(), []
        for f0 in bm.faces:
            if f0 in seen: continue
            island, stack = [], [f0]; seen.add(f0)
            while stack:
                f = stack.pop(); island.append(f)
                for e in f.edges:
                    for nf in e.link_faces:
                        if nf not in seen: seen.add(nf); stack.append(nf)
            if max(v.co.z for f in island for v in f.verts) > 0.95 and len(island) < len(bm.faces) * 0.3:
                drop += island
        bmesh.ops.delete(bm, geom=drop, context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        print('KART_POSTS dropped faces:', len(drop))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.transform(T_KART)
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    for m in kart_mats: me.materials.append(m)
    me.materials.append(M['Outline'])
    if name in PIVOT:
        piv = to_lofi(heads[PIVOT[name]])
        me.transform(Matrix.Translation(-piv)); o.location = piv
        if name == 'Kart_Steer':
            o['axis'] = gltf_dir((T_KART.to_3x3() @ (tails[PIVOT[name]] - heads[PIVOT[name]])).normalized())
        else:
            o['radius'] = round(max(v.co.z for v in me.vertices), 4)
    mod = o.modifiers.new('Outline', 'SOLIDIFY')
    mod.thickness = 0.02; mod.offset = 1.0; mod.use_flip_normals = True; mod.use_rim = False; mod.material_offset = 10
    o.parent = kart_root
    parts[name] = o

for o in imported: bpy.data.objects.remove(o)

# ---- one rig, ground at z = 0
rig = bpy.data.objects.new('Rig', None); scene.collection.objects.link(rig)
rig.location = (0, 0, -OFF.z)
lofi_root.parent = rig; kart_root.parent = rig
bpy.context.view_layer.update()

# ---- stats
dgs = bpy.context.evaluated_depsgraph_get(); tris = 0
pts = []
for o in scene.objects:
    if o.type == 'MESH':
        e = o.evaluated_get(dgs); me = e.to_mesh(); me.calc_loop_triangles(); tris += len(me.loop_triangles)
        pts += [e.matrix_world @ v.co for v in me.vertices]; e.to_mesh_clear()
mn = [min(p[i] for p in pts) for i in range(3)]; mxx = [max(p[i] for p in pts) for i in range(3)]

# ---- renders (EEVEE so the kart texture shows; backface culling draws the outline)
scene.render.engine = 'BLENDER_EEVEE'
w = bpy.data.worlds.new('W'); w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (0.85, 0.88, 0.92, 1); bg.inputs[1].default_value = 1.6
scene.world = w
sun = bpy.data.objects.new('Sun', bpy.data.lights.new('Sun', 'SUN')); sun.data.energy = 3.5
sun.rotation_euler = (0.7, 0.2, 0.9); scene.collection.objects.link(sun)
scene.render.resolution_x = 900; scene.render.resolution_y = 700
cd = bpy.data.cameras.new('Cam'); cam = bpy.data.objects.new('Cam', cd); scene.collection.objects.link(cam); scene.camera = cam
ctr = Vector((0, -0.3, 1.2))
views = {'kart_front34': (3.6, -5.2, 2.6), 'kart_side': (6.5, -0.3, 1.5), 'kart_chase': (0, 7.5, 4.0), 'kart_face': (1.0, -3.2, 2.6)}
for k, loc in views.items():
    cam.location = loc; cd.lens = 45 if k != 'kart_face' else 60
    tgt = ctr if k != 'kart_face' else Vector((0, -0.3, 1.9))
    cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = os.path.join(RENDER_DIR, k + '.png')
    bpy.ops.render.render(write_still=True)
for o in (cam, sun): bpy.data.objects.remove(o)

bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_apply=True, export_yup=True, export_extras=True)
print('KART_BUILD ' + json.dumps({'tris': tris, 'bounds': [mn, mxx], 'wheel_c': list(wheel_c), 'axis': list(col_axis),
      'steer_axis_gltf': list(parts['Kart_Steer']['axis']), 'radii': {n: parts[n]['radius'] for n in parts if n.startswith('Kart_Wheel')}}))
