"""Find where each imported track's barriers stand and write them into the track JSON as wall lines.
Run: blender -b --factory-startup --python walls_build.py -- <track.glb> <track.json> <kind: circuit|bridge> [probe]

For every centreline sample i the JSON gets wallL[i] / wallR[i]: the lateral distance (m) from the centreline to the
nearest barrier on the left / right, or 0 where there is none. Left = the +normal side used by the game (normal = (-t.z, t.x)).
Short gaps between barrier pieces are filled so karts can't slip through the joins.
"""
import bpy, sys, json, math
from mathutils import Vector, kdtree
from collections import Counter

argv = sys.argv[sys.argv.index('--') + 1:]
SRC, JSON_PATH, KIND = argv[0], argv[1], argv[2]
PROBE = len(argv) > 3
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=SRC)
bpy.context.view_layer.update()
data = json.load(open(JSON_PATH))
pts = data['points']                     # game coords: x, height, z (= -blender y)
N = len(pts); hw = data['halfWidth']
kd = kdtree.KDTree(N)
for i, p in enumerate(pts): kd.insert(Vector((p[0], -p[2], 0)), i)   # back to blender x, y
kd.balance()
def tangent(i):
    a, b = pts[(i - 1) % N], pts[(i + 1) % N]
    t = Vector((b[0] - a[0], b[2] - a[2])); return t.normalized()     # game x, z

def label(o):
    return o.parent.name if o.parent else o.name
if KIND == 'bridge':
    BARRIER = ('barriers', 'pneuWall', '3pneu', '1Bpneu', '1Wpneu', 'bridgeBarriers', 'arrowsLeft')
    objs = [o for o in sc.objects if o.type == 'MESH' and label(o).startswith(BARRIER)]
else:
    objs = [o for o in sc.objects if o.type == 'MESH' and o.name in ('Object_7',)]

samples = []   # (i, lat, height above road)
per = {}
for o in objs:
    key = label(o).split('.')[0]
    for v in o.data.vertices:
        w = o.matrix_world @ v.co
        co, i, d = kd.find(Vector((w.x, w.y, 0)))
        if d > 14: continue
        gx, gz = w.x, -w.y
        t = tangent(i); n = (-t.y, t.x)
        lat = (gx - pts[i][0]) * n[0] + (gz - pts[i][2]) * n[1]
        samples.append((i, lat, w.z - pts[i][1]))
        if 0.25 < w.z - pts[i][1] < 3: per.setdefault(key, []).append(round(abs(lat)))
if PROBE:
    print('PROBE per-piece |lat|', {k: sorted(Counter(v).items()) for k, v in per.items()})
    print('PROBE objs', len(objs), 'samples', len(samples))
    print('PROBE |lat| hist', sorted(Counter(round(abs(s[1])) for s in samples).items()))
    print('PROBE height hist', sorted(Counter(round(s[2], 1) for s in samples).items())[:40])
    raise SystemExit

# a barrier counts if it stands at least ~0.25 m proud of the road and sits beside it (not on the racing surface)
minLat = 2.6   # inside barriers on bends sit ~3 m from the (slightly inside-biased) centreline; nearer bits are decorations
wl = [0.0] * N; wr = [0.0] * N
for i, lat, h in samples:
    if h < 0.25 or h > 3 or abs(lat) < minLat or abs(lat) > 13: continue
    for k in (-1, 0, 1):   # spread each vertex over neighbouring samples
        j = (i + k) % N
        if lat > 0: wl[j] = lat if wl[j] == 0 else min(wl[j], lat)
        else: wr[j] = -lat if wr[j] == 0 else min(wr[j], -lat)
def fill(arr, gap=6):
    out = arr[:]
    for i in range(N):
        if out[i]: continue
        prev = next(((k, arr[(i - k) % N]) for k in range(1, gap + 1) if arr[(i - k) % N]), None)
        nxt = next(((k, arr[(i + k) % N]) for k in range(1, gap + 1) if arr[(i + k) % N]), None)
        if prev and nxt: out[i] = round(max(prev[1], nxt[1]), 2)
    return out
wl, wr = fill(wl), fill(wr)
data['wallL'] = [round(x, 2) for x in wl]; data['wallR'] = [round(x, 2) for x in wr]
json.dump(data, open(JSON_PATH, 'w'), separators=(',', ':'))
cov = lambda a: round(100 * sum(1 for x in a if x) / N, 1)
print('WALLS ' + json.dumps({'kind': KIND, 'objs': len(objs), 'samples': len(samples), 'coverL%': cov(wl), 'coverR%': cov(wr),
      'medianL': sorted(x for x in wl if x)[len([x for x in wl if x]) // 2] if any(wl) else None,
      'medianR': sorted(x for x in wr if x)[len([x for x in wr if x]) // 2] if any(wr) else None}))
