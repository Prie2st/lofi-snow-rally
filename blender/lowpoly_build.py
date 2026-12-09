"""Turn "Lowpoly Racetrack" into game data.
Run: blender -b --factory-startup --python lowpoly_build.py -- <lowpoly_racetrack.glb> <out_dir> <preview_dir>

Track: "Lowpoly Racetrack" by FSkala (https://sketchfab.com/3d-models/lowpoly-racetrack-a2bd81e85612454c8f978f38f1aae0f2), CC BY 4.0.
Changes: unused spare kit pieces removed; centreline, heights and bridge-wall flags extracted for the game.

Outputs (game coordinates: x, height, z = -blender_y):
  lowpoly.json   centreline (1 m spacing) with heights and wall flags (raised sections)
  lowpoly.glb    the kept track pieces (road, kerbs, bridge, barriers, signs)
"""
import bpy, sys, os, json, math
from mathutils import Vector, kdtree
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]
SRC, OUT_DIR, PREV = argv
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=SRC)
bpy.context.view_layer.update()

ROAD = ('straight', '90Turn', '180Turn', '30Turn', 'bridge.', 'start.', 'finish.', 'FinishStart')
def label(o):
    n = o.parent.name if o.parent else o.name
    return n
meshes = [o for o in sc.objects if o.type == 'MESH']
road_objs = [o for o in meshes if label(o).startswith(ROAD)]
print('ROAD_PIECES', len(road_objs))

# ray-cast all horizontal surfaces of the road pieces on a 1 m grid, several layers deep (bridge over road)
verts, polys = [], []
for o in road_objs:
    base = len(verts)
    verts += [o.matrix_world @ v.co for v in o.data.vertices]
    polys += [tuple(base + i for i in p.vertices) for p in o.data.polygons]
bvh = BVHTree.FromPolygons(verts, polys)
xs = [v.x for v in verts]; ys = [v.y for v in verts]
top = []
down = Vector((0, 0, -1))
gx = min(xs)
while gx <= max(xs):
    gy = min(ys)
    while gy <= max(ys):
        o = Vector((gx, gy, 40.0))
        for _ in range(8):
            loc, nrm, idx, dist = bvh.ray_cast(o, down, 100)
            if loc is None: break
            if nrm.z > 0.8: top.append(loc)    # upward-facing only: ramp and deck undersides are not road
            o = loc + down * 0.05
        gy += 1.0
    gx += 1.0
kd = kdtree.KDTree(len(top))
for i, p in enumerate(top): kd.insert(Vector((p.x, p.y, 0)), i)
kd.balance()

def disc(c, z, r=4.5, dz=0.8):
    # road samples around c at about height z; the median height keeps the trace on the road surface
    # instead of stepping up onto kerbs, walls or the deck above
    pts = [top[i] for (_, i, _) in kd.find_range(Vector((c.x, c.y, 0)), r) if abs(top[i].z - z) < dz]
    if not pts: return None
    s = Vector((0, 0, 0))
    for q in pts: s += q
    s /= len(pts)
    zs = sorted(q.z for q in pts); s.z = zs[len(zs) // 2]
    return s

# start on the start/finish straight, heading +y
road_z = min(top[i].z for (_, i, _) in kd.find_range(Vector((0.0, 2.0, 0)), 4))   # the road, not the gantry above it
start = disc(Vector((0.0, 2.0, 0)), road_z, 7.0)
p, d = start.copy(), Vector((0, 1, 0))
trace = [p.copy()]
slope = 0.0
STEP = 1.5
def step_ahead(p, d, slope):
    # road samples ahead of p (never behind, so the trace can't turn round), at the height the slope predicts;
    # if the road isn't there, try other climb/descent rates (the foot and top of a ramp)
    c = p + d * STEP
    best, best_n = None, 0
    for s_try in (slope, 0.0, 0.2, -0.2, 0.4, -0.4, 0.6, -0.6):
        zc = p.z + s_try * STEP
        pts = [top[i] for (_, i, _) in kd.find_range(Vector((c.x, c.y, 0)), 4.5)
               if abs(top[i].z - zc) < 0.5 and (top[i].x - p.x) * d.x + (top[i].y - p.y) * d.y > 0.4]
        if len(pts) >= 12:
            best = pts; break
        if len(pts) > best_n: best, best_n = pts, len(pts)
    if not best: return None
    s = Vector((0, 0, 0))
    for q in best: s += q
    s /= len(best)
    zs = sorted(q.z for q in best); s.z = zs[len(zs) // 2]
    return s

for step in range(6000):
    q = step_ahead(p, d, slope)
    if q is None: raise SystemExit(f'trace lost at step {step} near {p}')
    nd = Vector((q.x - p.x, q.y - p.y, 0))
    if nd.length < 0.3: raise SystemExit(f'trace stalled at {p}')
    slope = slope * 0.5 + 0.5 * (q.z - p.z) / nd.length
    nd.normalize()
    d = (d * 0.6 + nd * 0.4).normalized()
    p = q; trace.append(p.copy())
    if step > 200 and (Vector((p.x, p.y)) - Vector((start.x, start.y))).length < 2.0 and abs(p.z - start.z) < 1.0:
        break
else:
    raise SystemExit('trace did not close')

def resample(pts, spacing):
    out = [pts[0]]; acc = 0.0
    loop = pts + [pts[0]]
    for a, b in zip(loop, loop[1:]):
        seg = (b - a).length
        while acc + seg >= spacing and seg > 0:
            t = (spacing - acc) / seg
            a = a.lerp(b, t); out.append(a); seg = (b - a).length; acc = 0.0
        acc += seg
    return out[:-1] if (out[-1] - out[0]).length < spacing * 0.5 else out
cl = resample(trace, 1.0)
for _ in range(3):
    n = len(cl); cl = [(cl[i - 1] + cl[i] * 2 + cl[(i + 1) % n]) / 4 for i in range(n)]
N = len(cl)
length = sum((cl[(i + 1) % N] - cl[i]).length for i in range(N))
walls = [1 if q.z > 0.8 else 0 for q in cl]           # raised sections (bridge and its ramps) get side walls

# keep only pieces near the loop (drops the spare kit pieces); everything else goes
kd_cl = kdtree.KDTree(N)
for i, q in enumerate(cl): kd_cl.insert(Vector((q.x, q.y, 0)), i)
kd_cl.balance()
kept = removed = 0
for o in list(meshes):
    # keep a piece only if most of it hugs the loop (the file also holds a second, partial layout beside it)
    vs = o.data.vertices
    step = max(1, len(vs) // 300)
    sample = [o.matrix_world @ vs[i].co for i in range(0, len(vs), step)]
    frac = sum(1 for v in sample if kd_cl.find(Vector((v.x, v.y, 0)))[2] < 10) / max(1, len(sample))
    if frac < 0.6: bpy.data.objects.remove(o); removed += 1
    else: kept += 1
for o in list(sc.objects):
    if o.type == 'EMPTY' and not o.children: bpy.data.objects.remove(o)

os.makedirs(OUT_DIR, exist_ok=True)
def g(v): return [round(v.x, 3), round(v.z, 3), round(-v.y, 3)]
data = {'name': 'Lowpoly Racetrack', 'length': round(length, 1), 'halfWidth': 4.6, 'points': [g(q) for q in cl], 'walls': walls,
        'credit': {'title': 'Lowpoly Racetrack', 'author': 'FSkala', 'license': 'CC BY 4.0',
                   'source': 'https://sketchfab.com/3d-models/lowpoly-racetrack-a2bd81e85612454c8f978f38f1aae0f2'}}
with open(os.path.join(OUT_DIR, 'lowpoly.json'), 'w') as f: json.dump(data, f, separators=(',', ':'))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT_DIR, 'lowpoly.glb'), export_format='GLB', export_yup=True)

# preview: top view with the traced line (orange where walled)
def mat(name, rgb):
    m = bpy.data.materials.new(name); m.use_nodes = True
    m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*rgb, 1); return m
cv = bpy.data.curves.new('CL', 'CURVE'); cv.dimensions = '3D'; cv.bevel_depth = 0.8
sp = cv.splines.new('POLY'); sp.points.add(N - 1)
for i, q in enumerate(cl): sp.points[i].co = (q.x, q.y, q.z + 1.0, 1)
sp.use_cyclic_u = True
clo = bpy.data.objects.new('CL', cv); sc.collection.objects.link(clo); clo.data.materials.append(mat('Line', (0.1, 0.6, 1.0)))
for i, q in enumerate(cl):
    if walls[i] and i % 6 == 0:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.2, location=(q.x, q.y, q.z + 2)); bpy.context.object.data.materials.append(mat('W', (1, 0.5, 0)))
bpy.ops.mesh.primitive_uv_sphere_add(radius=3, location=(cl[0].x, cl[0].y, cl[0].z + 3)); bpy.context.object.data.materials.append(mat('S', (0, 0.9, 0.2)))
bpy.ops.mesh.primitive_uv_sphere_add(radius=2, location=(cl[15].x, cl[15].y, cl[15].z + 3)); bpy.context.object.data.materials.append(mat('S2', (0, 0.5, 0.1)))
sc.render.engine = 'BLENDER_EEVEE'
w = bpy.data.worlds.new('W'); w.use_nodes = True; w.node_tree.nodes['Background'].inputs[1].default_value = 1.2; sc.world = w
sun = bpy.data.objects.new('Sun', bpy.data.lights.new('Sun', 'SUN')); sun.data.energy = 3; sun.rotation_euler = (0.5, 0.2, 0.7); sc.collection.objects.link(sun)
xs = [q.x for q in cl]; ys = [q.y for q in cl]
cd = bpy.data.cameras.new('C'); cd.type = 'ORTHO'; cd.ortho_scale = max(max(xs) - min(xs), max(ys) - min(ys)) * 1.15; cd.clip_end = 1000
cam = bpy.data.objects.new('C', cd); sc.collection.objects.link(cam); sc.camera = cam
cam.location = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, 200)
sc.render.resolution_x = 1000; sc.render.resolution_y = 1000
sc.render.filepath = os.path.join(PREV, 'lowpoly_top.png'); bpy.ops.render.render(write_still=True)
hs = [q.z for q in cl]
print('LOWPOLY ' + json.dumps({'samples': N, 'length_m': round(length, 1), 'height': [round(min(hs), 2), round(max(hs), 2)],
      'wall_samples': sum(walls), 'kept': kept, 'removed': removed, 'top_samples': len(top), 'start': list(start)}))
