"""Trophy NFT images for the lofi_rally Move package (wallets show these): gold.png, record.png, cup.png, 512x512.
Run: blender -b --factory-startup --python trophies_build.py -- <out_dir>
"""
import bpy, sys, os, math
from mathutils import Vector

OUT = sys.argv[sys.argv.index('--') + 1]
os.makedirs(OUT, exist_ok=True)

def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c) + (1,)

def mat(name, hexc, metal=0.0, rough=0.35, emit=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = lin(hexc); b.inputs['Metallic'].default_value = metal; b.inputs['Roughness'].default_value = rough
    if emit:
        b.inputs['Emission Color'].default_value = lin(emit); b.inputs['Emission Strength'].default_value = 1.0
    return m

def lathe(name, profile, m, segs=64):
    """revolve (radius, height) points round the Z axis"""
    verts, faces = [], []
    for i in range(segs):
        a = i / segs * math.tau
        for r, z in profile:
            verts.append((r * math.cos(a), r * math.sin(a), z))
    n = len(profile)
    for i in range(segs):
        j = (i + 1) % segs
        for k in range(n - 1):
            faces.append((i * n + k, j * n + k, j * n + k + 1, i * n + k + 1))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); ob.data.materials.append(m)
    return ob

def text(body, size, z, m, y=-1.2):
    bpy.ops.object.text_add(location=(0, y, z))
    t = bpy.context.object; t.data.body = body; t.data.size = size; t.data.align_x = 'CENTER'; t.data.align_y = 'CENTER'
    t.data.extrude = 0.03; t.rotation_euler = (math.radians(90), 0, 0); t.data.materials.append(m)
    return t

def scene(bg_top, bg_bottom):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'; sc.render.resolution_x = sc.render.resolution_y = 512
    sc.render.film_transparent = False
    w = bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True
    nt = w.node_tree; bg = nt.nodes['Background']
    tc = nt.nodes.new('ShaderNodeTexCoord'); grad = nt.nodes.new('ShaderNodeTexGradient'); ramp = nt.nodes.new('ShaderNodeValToRGB')
    mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Rotation'].default_value = (0, math.radians(-90), 0)
    nt.links.new(tc.outputs['Window'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], grad.inputs['Vector'])
    nt.links.new(grad.outputs['Fac'], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], bg.inputs['Color'])
    ramp.color_ramp.elements[0].color = lin(bg_bottom); ramp.color_ramp.elements[1].color = lin(bg_top)
    bg.inputs['Strength'].default_value = 1.6
    key = bpy.data.objects.new('key', bpy.data.lights.new('key', 'AREA')); key.data.energy = 900; key.data.size = 4
    key.location = (3, -4, 5); key.rotation_euler = (math.radians(50), 0, math.radians(35)); sc.collection.objects.link(key)
    rim = bpy.data.objects.new('rim', bpy.data.lights.new('rim', 'AREA')); rim.data.energy = 500; rim.data.size = 3
    rim.location = (-3, 3, 4); rim.rotation_euler = (math.radians(-45), 0, math.radians(200)); sc.collection.objects.link(rim)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
    cam.location = (0, -7.2, 1.6); cam.rotation_euler = (math.radians(86), 0, 0); cam.data.lens = 50
    # snowy plinth
    lathe('plinth', [(0, -1.25), (1.6, -1.25), (1.6, -1.0), (1.35, -0.92), (0, -0.92)], mat('snow', '#f2f7fb', rough=0.9))
    return sc

def render(sc, name):
    sc.render.filepath = os.path.join(OUT, name); bpy.ops.render.render(write_still=True)

gold = lambda: mat('gold', '#ffc53d', metal=0.55, rough=0.28, emit='#7a5410')   # bright even with nothing to reflect
ink = lambda: mat('ink', '#0f2233', rough=0.6)

# 1) gold medal: a disc on a ribbon, with a snowflake
sc = scene('#7cc4e8', '#0f2233')
rib = mat('ribbon', '#e5484d', rough=0.6)
for s in (1, -1):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(s * 0.45, 0.1, 2.0)); r = bpy.context.object
    r.scale = (0.28, 0.04, 1.3); r.rotation_euler = (0, s * math.radians(18), 0); r.data.materials.append(rib)
bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=1.25, depth=0.22, location=(0, 0, 0.55), rotation=(math.radians(90), 0, 0))
disc = bpy.context.object; disc.data.materials.append(gold()); bpy.ops.object.shade_smooth()
text('❄', 1.3, 0.5, ink(), y=-0.14)
text('GOLD', 0.42, -0.42, ink(), y=-0.13)
render(sc, 'gold.png')

# 2) track record: an ice trophy with a stopwatch star
sc = scene('#bfe8ff', '#1d4f7a')
ice = mat('ice', '#a8e2ff', metal=0.0, rough=0.08, emit='#2b86c9')
lathe('cup', [(0, -0.92), (0.75, -0.92), (0.75, -0.8), (0.22, -0.7), (0.18, 0.1), (0.35, 0.3), (0.95, 0.9), (1.05, 1.9), (0.98, 1.95), (0.88, 1.0), (0, 0.85)], ice)
for s in (1, -1):
    bpy.ops.mesh.primitive_torus_add(major_radius=0.36, minor_radius=0.07, location=(s * 1.05, 0, 1.35), rotation=(math.radians(90), 0, 0))
    bpy.context.object.data.materials.append(ice)
render(sc, 'record.png')

# 3) Snow Cup champion: a big gold cup with a snowflake
sc = scene('#ffe7a8', '#7a3c1d')
g = gold()
lathe('cup', [(0, -0.92), (0.8, -0.92), (0.8, -0.78), (0.25, -0.68), (0.2, 0.05), (0.4, 0.25), (1.0, 0.85), (1.12, 2.0), (1.04, 2.06), (0.93, 1.0), (0, 0.85)], g)
for s in (1, -1):
    bpy.ops.mesh.primitive_torus_add(major_radius=0.42, minor_radius=0.08, location=(s * 1.12, 0, 1.4), rotation=(math.radians(90), 0, 0))
    bpy.context.object.data.materials.append(g)
text('❄', 0.8, 1.25, mat('snowflake', '#f2f7fb', rough=0.4), y=-1.13)
render(sc, 'cup.png')
print('TROPHIES_DONE')
