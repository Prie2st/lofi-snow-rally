"""Turn "Race Track - C .001 - 3.3km" into game data.
Run: blender -b --factory-startup --python circuit_build.py -- <track.glb> <out_dir> <preview_dir>

Track: "Race Track - C .001 - 3.3km" by Kristo.V
(https://sketchfab.com/3d-models/race-track-c-001-33km-ae5378bd1cde4f13830eec4bf71eb3bd), CC BY-NC 4.0 (non-commercial).
Changes: start marker removed, road/kerb meshes re-coloured, snow terrain and centreline data generated around it.

Outputs (game coordinates: x, height, z = -blender_y):
  circuit.json        centreline (1 m spacing): x, y(height), z, plus bridge flags
  circuit.glb         road + kerbs + terrain meshes
"""
import bpy, bmesh, sys, os, json, math, random
from mathutils import Vector, kdtree

argv = sys.argv[sys.argv.index('--') + 1:]
SRC, OUT_DIR, PREV = argv
random.seed(3)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=SRC)
bpy.context.view_layer.update()

road = bpy.data.objects['Object_4']
W = road.matrix_world
# road-top samples: ray-cast down on a 1.5 m grid (the straights are a few very long triangles, so vertices are too sparse);
# after each hit, cast again from below it so the road under the bridge is sampled too
from mathutils.bvhtree import BVHTree
wv = [W @ v.co for v in road.data.vertices]
bvh = BVHTree.FromPolygons(wv, [tuple(p.vertices) for p in road.data.polygons])
xs_ = [v.x for v in wv]; ys_ = [v.y for v in wv]
top = []
down = Vector((0, 0, -1))
gx = min(xs_)
while gx <= max(xs_):
    gy = min(ys_)
    while gy <= max(ys_):
        o = Vector((gx, gy, 60.0))
        hits = []
        for _ in range(6):   # the slab is closed: hits alternate top, bottom, top, bottom ...
            loc, nrm, idx, dist = bvh.ray_cast(o, down, 200)
            if loc is None: break
            hits.append(loc); o = loc + down * 0.05
        top += hits[0::2]
        gy += 1.5
    gx += 1.5
kd = kdtree.KDTree(len(top))
for i, p in enumerate(top): kd.insert(Vector((p.x, p.y, 0)), i)
kd.balance()

def disc_centroid(c, z, r=6.0):
    pts = [top[i] for (_, i, _) in kd.find_range(Vector((c.x, c.y, 0)), r) if abs(top[i].z - z) < 2.0]
    if not pts: return None
    s = Vector((0, 0, 0))
    for q in pts: s += q
    return s / len(pts)

# start at the little marker on the road; direction = the road's long axis there (principal axis), pointing +y
_, i0, _ = kd.find(Vector((101.0, -210.0, 0)))
start = disc_centroid(Vector((101.0, -210.0, 0)), top[i0].z, 9.0)
local = [top[i] for (_, i, _) in kd.find_range(Vector((start.x, start.y, 0)), 14) if abs(top[i].z - start.z) < 2]
cxx = sum((q.x - start.x) ** 2 for q in local); cyy = sum((q.y - start.y) ** 2 for q in local); cxy = sum((q.x - start.x) * (q.y - start.y) for q in local)
ang = 0.5 * math.atan2(2 * cxy, cxx - cyy)
d = Vector((math.cos(ang), math.sin(ang), 0))
if d.y < 0: d = -d
print('START', start, 'dir', d, 'local pts', len(local))
p = start.copy()
trace = [p.copy()]
for step in range(3000):
    q = disc_centroid(p + d * 3.0, p.z)
    if q is None: raise SystemExit(f'trace lost at step {step} near {p}')
    nd = Vector((q.x - p.x, q.y - p.y, 0))
    if nd.length < 0.5: raise SystemExit(f'trace stalled at {p}')
    nd.normalize()
    d = (d * 0.5 + nd * 0.5).normalized()
    p = q
    trace.append(p.copy())
    if step > 200 and (Vector((p.x, p.y)) - Vector((start.x, start.y))).length < 3.5 and abs(p.z - start.z) < 1.5:
        break
else:
    raise SystemExit('trace did not close')

# resample to 1 m, smooth a little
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
    n = len(cl)
    cl = [(cl[i - 1] + cl[i] * 2 + cl[(i + 1) % n]) / 4 for i in range(n)]
N = len(cl)
length = sum((cl[(i + 1) % N] - cl[i]).length for i in range(N))

# road surface height = average top-sample height near each centreline point (centroid z already is)
# bridge flags: another part of the road passes underneath (more than 3 m lower) within 12 m
kd_cl = kdtree.KDTree(N)
for i, q in enumerate(cl): kd_cl.insert(Vector((q.x, q.y, 0)), i)
kd_cl.balance()
bridge = []
for i, q in enumerate(cl):
    under = any(cl[j].z < q.z - 3 and min(abs(j - i), N - abs(j - i)) > 60 for (_, j, _) in kd_cl.find_range(Vector((q.x, q.y, 0)), 12))
    bridge.append(1 if under else 0)
# widen flags a little so the rails cover the whole span
bridge = [1 if any(bridge[(i + k) % N] for k in range(-8, 9)) else 0 for i in range(N)]

# ---------- terrain: snow ground that hugs the road and rolls away from it ----------
xs = [q.x for q in cl]; ys = [q.y for q in cl]
pad = 140
x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
base = sum(q.z for q in cl) / N - 2.0
STEP = 4.0
nx, ny = int((x1 - x0) / STEP) + 1, int((y1 - y0) / STEP) + 1
def ground(x, y):
    # smooth blend of nearby road heights (inverse-distance), never above any road within 6.5 m,
    # rolling away into gentle snowy hills further out
    here = Vector((x, y, 0))
    near = kd_cl.find_range(here, 30)
    co, j, dist = kd_cl.find(here)
    if near:
        wsum = hsum = 0.0
        for (_, k, d) in near:
            w_ = 1.0 / max(d, 1.0) ** 2; wsum += w_; hsum += w_ * cl[k].z
        h = hsum / wsum
    else:
        h = cl[j].z
    cap = [cl[k].z for (_, k, d) in kd_cl.find_range(here, 6.5)]
    if cap: h = min(h, min(cap))
    h -= 0.15
    t = min(1.0, max(0.0, (dist - 12) / 80)); t = t * t * (3 - 2 * t)
    hill = math.sin(x * 0.021) * math.cos(y * 0.017) * 5 + math.sin(x * 0.007 + 1.3) * 6
    return h * (1 - t) + (base + hill * 0.6 + t * 4) * t
bm = bmesh.new()
grid = [[bm.verts.new((x0 + i * STEP, y0 + j * STEP, ground(x0 + i * STEP, y0 + j * STEP))) for j in range(ny)] for i in range(nx)]
# heights for the game, i-major, rows running along game z ascending (= blender y descending)
terrain_h = [round(grid[i][ny - 1 - jj].co.z, 2) for i in range(nx) for jj in range(ny)]
for i in range(nx - 1):
    for j in range(ny - 1):
        bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
tme = bpy.data.meshes.new('Circuit_Terrain'); bm.to_mesh(tme); bm.free()
for p_ in tme.polygons: p_.use_smooth = True
terrain = bpy.data.objects.new('Circuit_Terrain', tme); sc.collection.objects.link(terrain)

# ---------- keep road + kerbs + shoulders, drop the start marker ----------
def mat(name, rgb):
    m = bpy.data.materials.new(name); m.diffuse_color = (*rgb, 1)
    m.use_nodes = True
    m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*rgb, 1)
    return m
M = {'Asphalt': mat('Asphalt', (0.06, 0.065, 0.075)), 'KerbRed': mat('KerbRed', (0.8, 0.08, 0.08)),
     'KerbWhite': mat('KerbWhite', (0.9, 0.9, 0.9)), 'Shoulder': mat('Shoulder', (0.02, 0.022, 0.026)),
     'Snow': mat('Snow', (0.9, 0.93, 0.96))}
keep = {'Object_4': ('Circuit_Road', 'Asphalt'), 'Object_5': ('Circuit_KerbRed', 'KerbRed'),
        'Object_6': ('Circuit_KerbWhite', 'KerbWhite'), 'Object_7': ('Circuit_Shoulder', 'Shoulder')}
for o in list(sc.objects):
    if o.type != 'MESH': continue
    if o.name in keep:
        new_name, mname = keep[o.name]
        me = o.data.copy(); me.transform(o.matrix_world); me.materials.clear(); me.materials.append(M[mname])
        n = bpy.data.objects.new(new_name, me); sc.collection.objects.link(n)
terrain.data.materials.append(M['Snow'])
for o in list(sc.objects):
    if not o.name.startswith('Circuit_'): bpy.data.objects.remove(o)

# ---------- outputs ----------
os.makedirs(OUT_DIR, exist_ok=True)
def g(v): return [round(v.x, 3), round(v.z, 3), round(-v.y, 3)]   # blender -> game
data = {'name': 'Circuit C', 'length': round(length, 1), 'halfWidth': 4.5,
        'points': [g(q) for q in cl], 'bridge': bridge,
        'terrain': {'x0': round(x0, 2), 'z0': round(-(y0 + (ny - 1) * STEP), 2), 'step': STEP, 'nx': nx, 'nz': ny, 'h': terrain_h},
        'credit': {'title': 'Race Track - C .001 - 3.3km', 'author': 'Kristo.V', 'license': 'CC BY-NC 4.0',
                   'source': 'https://sketchfab.com/3d-models/race-track-c-001-33km-ae5378bd1cde4f13830eec4bf71eb3bd'}}
with open(os.path.join(OUT_DIR, 'circuit.json'), 'w') as f: json.dump(data, f, separators=(',', ':'))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT_DIR, 'circuit.glb'), export_format='GLB', export_yup=True)
print('TERRAIN_CHECK', nx, ny, len(terrain_h))

# ---------- preview: top view with the traced centreline ----------
cv = bpy.data.curves.new('CL', 'CURVE'); cv.dimensions = '3D'; cv.bevel_depth = 1.6
sp = cv.splines.new('POLY'); sp.points.add(N - 1)
for i, q in enumerate(cl): sp.points[i].co = (q.x, q.y, q.z + 1.5, 1)
sp.use_cyclic_u = True
clo = bpy.data.objects.new('CL', cv); sc.collection.objects.link(clo)
clo.data.materials.append(mat('Line', (0.1, 0.6, 1.0)))
for i, q in enumerate(cl):
    if bridge[i] and i % 4 == 0:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=3, location=(q.x, q.y, q.z + 3))
        bpy.context.object.data.materials.append(mat('B', (1, 0.5, 0)))
sc.render.engine = 'BLENDER_EEVEE'
w = bpy.data.worlds.new('W'); w.use_nodes = True; w.node_tree.nodes['Background'].inputs[1].default_value = 1.2; sc.world = w
sun = bpy.data.objects.new('S', bpy.data.lights.new('S', 'SUN')); sun.data.energy = 3; sun.rotation_euler = (0.5, 0.2, 0.7); sc.collection.objects.link(sun)
cd = bpy.data.cameras.new('C'); cd.type = 'ORTHO'; cd.ortho_scale = max(x1 - x0, y1 - y0); cd.clip_end = 2000
cam = bpy.data.objects.new('C', cd); sc.collection.objects.link(cam); sc.camera = cam
cam.location = ((x0 + x1) / 2, (y0 + y1) / 2, 500)
sc.render.resolution_x = 900; sc.render.resolution_y = int(900 * (y1 - y0) / (x1 - x0))
sc.render.filepath = os.path.join(PREV, 'circuit_top.png'); bpy.ops.render.render(write_still=True)
cd.type = 'PERSP'; cd.lens = 30
cam.location = (x0 + 40, y0 - 60, 220); cam.rotation_euler = (Vector(((x0 + x1) / 2, (y0 + y1) / 2, 0)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
sc.render.resolution_x = 1100; sc.render.resolution_y = 700
sc.render.filepath = os.path.join(PREV, 'circuit_persp.png'); bpy.ops.render.render(write_still=True)
hs = [q.z for q in cl]
print('CIRCUIT ' + json.dumps({'trace_steps': len(trace), 'samples': N, 'length_m': round(length, 1), 'height': [round(min(hs), 2), round(max(hs), 2)],
      'bridge_samples': sum(bridge), 'terrain_grid': [nx, ny], 'top_samples': len(top)}))
