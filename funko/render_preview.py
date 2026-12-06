"""Importa la malla en Blender y renderiza vistas de control (espalda, perfil, frente, 3/4).

Uso: python3 render_preview.py malla_color.ply carpeta_salida [color|gris] [blend]
Con un .ply con colores por vértice se obtiene la guía de pintura.
"""
import bpy, sys, math, os

src, outdir = sys.argv[1], sys.argv[2]
mode = sys.argv[3] if len(sys.argv) > 3 else "color"
save_blend = "blend" in sys.argv[4:]
os.makedirs(outdir, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
if src.lower().endswith(".ply"):
    bpy.ops.wm.ply_import(filepath=src)
else:
    bpy.ops.wm.stl_import(filepath=src)
obj = bpy.context.selected_objects[0]
obj.name = "Figura_Tenista"
bpy.ops.object.shade_smooth()

scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = 'MILLIMETERS'
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 48
scene.cycles.use_denoising = False
scene.view_settings.view_transform = 'Standard'

mat = bpy.data.materials.new("figura")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes.get("Principled BSDF")
bsdf.inputs["Roughness"].default_value = 0.45
if mode == "color" and obj.data.color_attributes:
    attr = nt.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = obj.data.color_attributes[0].name
    nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
else:
    bsdf.inputs["Base Color"].default_value = (0.75, 0.72, 0.70, 1)
obj.data.materials.append(mat)

for loc, energy in (((-300, -400, 400), 2.2e6), ((400, -200, 250), 1.2e6), ((0, 400, 300), 1.6e6),
                    ((-400, 150, 150), 9e5), ((0, -300, 40), 5e5)):
    ld = bpy.data.lights.new("l", 'POINT'); ld.energy = energy; ld.shadow_soft_size = 80
    lo = bpy.data.objects.new("l", ld); lo.location = loc; scene.collection.objects.link(lo)
scene.render.resolution_x = 1200
scene.render.resolution_y = 1920
scene.world = bpy.data.worlds.new("w")
scene.world.use_nodes = True
bg = scene.world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.55, 0.54, 0.58, 1)
bg.inputs[1].default_value = 0.9

cam_data = bpy.data.cameras.new("cam")
cam_data.type = 'ORTHO'
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
tgt = bpy.data.objects.new("tgt", None); scene.collection.objects.link(tgt)
con = cam.constraints.new('TRACK_TO'); con.target = tgt
con.track_axis = 'TRACK_NEGATIVE_Z'; con.up_axis = 'UP_Y'
views = {
    "espalda": ((0, 400, 76), (-4, 0, 76), 165),
    "perfil": ((-400, 0, 76), (0, 4, 76), 165),
    "frente": ((0, -400, 76), (-4, 0, 76), 165),
    "tres_cuartos": ((-240, -320, 140), (-4, 0, 74), 172),
    "cara": ((0, -400, 112), (0, 0, 112), 80),
}
for name, (loc, t, osc) in views.items():
    cam.location = loc; tgt.location = t; cam_data.ortho_scale = osc
    scene.render.filepath = os.path.join(outdir, f"{name}_{mode}.png")
    bpy.ops.render.render(write_still=True)

if save_blend:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(outdir, "figura_tenista.blend"), compress=True)
