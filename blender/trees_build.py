"""Slim "Low Poly Trees Free" down for the game: base colour (with leaf alpha) only, 512 px textures.
Run: blender -b --factory-startup --python trees_build.py -- <low_poly_trees_free.glb> <out.glb>

Trees: "Low Poly Trees Free" by Nicholas-3D (https://sketchfab.com/3d-models/low-poly-trees-free-6a2952e0ebdd41fa93cefda6ae0a4102), CC BY 4.0.
Changes: normal/roughness maps dropped, textures reduced to 512 px.
"""
import bpy, sys, json
argv = sys.argv[sys.argv.index('--') + 1:]
SRC, OUT = argv
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
report = {}
for m in bpy.data.materials:
    if not m.node_tree: continue
    nt = m.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf: continue
    keep = set()
    for sock in ('Base Color', 'Alpha'):
        for l in bsdf.inputs[sock].links:
            keep.add(l.from_node)
    for n in list(nt.nodes):
        if n.type == 'TEX_IMAGE' and n not in keep: nt.nodes.remove(n)
        elif n.type == 'NORMAL_MAP': nt.nodes.remove(n)
    imgs = []
    for n in keep:
        if n.type == 'TEX_IMAGE' and n.image:
            if n.image.size[0] > 512: n.image.scale(512, 512)
            imgs.append([n.image.name, list(n.image.size), n.image.file_format])
    report[m.name] = {'images': imgs, 'blend': getattr(m, 'surface_render_method', ''), 'alpha_linked': bool(bsdf.inputs['Alpha'].links)}
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_yup=True)
print('TREES ' + json.dumps(report))
