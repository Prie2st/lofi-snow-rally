"""Slim "Realistic fir trees pack (LODS, gameready)" into a game tree kit.
Run: blender -b --factory-startup --python fir_build.py -- <realistic_fir_trees_pack_lods_gameready.glb> <out.glb> <preview.png>

Trees: "Realistic fir trees pack (LODS, gameready)" by LOLIPOP
(https://sketchfab.com/3d-models/realistic-fir-trees-pack-lods-gameready-f58e8b6d733e4b0586e5b7db847b89e7), CC BY 4.0.
Changes: one detail level kept per tree for close range (LOD2 for the six large/medium firs, LOD0 for the three small ones)
plus the 20-triangle billboard (LOD3) for distance; textures reduced to 256-512 px.

Output objects, each standing on the origin (trunk base at 0,0,0):
  Fir_<k>_bark, Fir_<k>_leaf   close-range tree k (k = 1..9)   materials "Bark", "Leaf"
  Fir_<k>_far                  billboard tree k                material  "Bill_<k>"
"""
import bpy, bmesh, sys, json
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:]
SRC, OUT, PREVIEW = argv
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=SRC)
bpy.context.view_layer.update()
src_objs = [o for o in sc.objects if o.type == 'MESH']

def lod_parts(tree, level):
    out = []
    for o in src_objs:
        par = o.parent.name if o.parent else ''
        if par == f'{tree}_LOD{level}': out.append(o)
    return out
def mat_key(o):
    m = o.data.materials[0].name if o.data.materials else ''
    return 'Bark' if m.startswith('Bark') else 'Leaf' if m.startswith('Brunches') else m

# tidy materials: shared Bark / Leaf, one billboard material per tree; shrink textures
for m in bpy.data.materials:
    if m.name.startswith('Bark_Mat'): m.name = 'Bark'
    elif m.name.startswith('Brunches_Mat'): m.name = 'Leaf'
    elif 'Billboard' in m.name:
        k = m.name.split('_')[2]; m.name = f'Bill_{k}'
for img in bpy.data.images:
    w, h = img.size
    if w == 0: continue
    lim = 256 if max(w, h) <= 512 and img.name not in () else 512
    if max(w, h) > lim:
        s = lim / max(w, h); img.scale(max(1, int(w * s)), max(1, int(h * s)))
for m in bpy.data.materials:   # drop everything but base colour (+ its alpha)
    if not m.node_tree: continue
    b = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not b: continue
    keep = {l.from_node for s in ('Base Color', 'Alpha') for l in b.inputs[s].links}
    for n in list(m.node_tree.nodes):
        if (n.type == 'TEX_IMAGE' and n not in keep) or n.type == 'NORMAL_MAP': m.node_tree.nodes.remove(n)

def merged(name, objs, offset):
    bm = bmesh.new()
    mats = []
    for o in objs:
        me = o.data.copy(); me.transform(o.matrix_world)
        if o.matrix_world.determinant() < 0: me.flip_normals()
        for p in me.polygons:
            mname = me.materials[p.material_index].name if me.materials else ''
            if mname not in mats: mats.append(mname)
        remap = [mats.index(m.name) for m in me.materials] if me.materials else [0]
        for p in me.polygons: p.material_index = remap[p.material_index]
        bm.from_mesh(me)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.transform(Matrix.Translation(-offset))
    for mn in mats: me.materials.append(bpy.data.materials[mn])
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    return ob

TREES = ['Christmas tree'] + [f'Christmas tree_{i}' for i in range(2, 10)]
report, made = {}, []
for k, tree in enumerate(TREES, start=1):
    near_level = 2 if k <= 6 else 0
    near = lod_parts(tree, near_level)
    bark = [o for o in near if mat_key(o) == 'Bark']; leaf = [o for o in near if mat_key(o) == 'Leaf']
    far = lod_parts(tree, 3)
    if not near or not far: report[tree] = 'missing parts'; continue
    # stand the tree on its trunk base: centre of the bark in x/y, lowest point of the whole tree in z
    pts = [o.matrix_world @ v.co for o in (bark or near) for v in o.data.vertices]
    allz = [(o.matrix_world @ v.co).z for o in near for v in o.data.vertices]
    off = Vector(((min(p.x for p in pts) + max(p.x for p in pts)) / 2, (min(p.y for p in pts) + max(p.y for p in pts)) / 2, min(allz)))
    objs = []
    if bark: objs.append(merged(f'Fir_{k}_bark', bark, off))
    if leaf: objs.append(merged(f'Fir_{k}_leaf', leaf, off))
    # the pack lays the detail levels out side by side, so the billboard gets its own offset (centre x/y, base z)
    fp = [o.matrix_world @ v.co for o in far for v in o.data.vertices]
    foff = Vector(((min(p.x for p in fp) + max(p.x for p in fp)) / 2, (min(p.y for p in fp) + max(p.y for p in fp)) / 2, min(p.z for p in fp)))
    objs.append(merged(f'Fir_{k}_far', far, foff))
    made += objs
    tris = 0
    for ob in objs[:-1]:
        ob.data.calc_loop_triangles(); tris += len(ob.data.loop_triangles)
    report[f'Fir_{k}'] = {'near_lod': near_level, 'near_tris': tris, 'height': round(max(allz) - min(allz), 2)}

for o in list(sc.objects):
    if o not in made: bpy.data.objects.remove(o)
bpy.ops.outliner.orphans_purge(do_recursive=True)

# preview: the nine close-range trees in a row, billboards behind
for i, o in enumerate(made):
    k = int(o.name.split('_')[1])
    o.location = ((k - 5) * 6.5, 14 if o.name.endswith('_far') else 0, 0)
sc.render.engine = 'BLENDER_EEVEE'
w = bpy.data.worlds.new('W'); w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (0.82, 0.88, 0.94, 1)
w.node_tree.nodes['Background'].inputs[1].default_value = 1.4; sc.world = w
sun = bpy.data.objects.new('S', bpy.data.lights.new('S', 'SUN')); sun.data.energy = 3.2; sun.rotation_euler = (0.7, 0.1, 0.6); sc.collection.objects.link(sun)
cd = bpy.data.cameras.new('C'); cd.lens = 32; cam = bpy.data.objects.new('C', cd); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0, -42, 9); cam.rotation_euler = (Vector((0, 4, 4.5)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
sc.render.resolution_x = 1400; sc.render.resolution_y = 620; sc.render.filepath = PREVIEW
bpy.ops.render.render(write_still=True)
for o in made: o.location = (0, 0, 0)
bpy.data.objects.remove(cam); bpy.data.objects.remove(sun)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_yup=True)
print('FIRKIT ' + json.dumps({'trees': report, 'objects': [o.name for o in made], 'images': [[i.name, list(i.size)] for i in bpy.data.images if i.size[0]]}))
