"""Render the actual rig at rest as a neutral clay study. Run on Art/Figure/Figure.blend."""
import sys
from pathlib import Path
from math import radians
import bpy
from mathutils import Matrix, Vector

scene = bpy.context.scene
full = "--look" in sys.argv or "--full" in sys.argv
quick = "--quick" in sys.argv or "--look" in sys.argv
subject = bpy.data.objects["Figure"]
out = Path(__file__).resolve().parents[1] / "Art" / "Studies"
out.mkdir(exist_ok=True, parents=True)
for old in list(scene.objects):
    old.hide_render = True
rig = subject.parent
for bone in rig.pose.bones:
    bone.matrix_basis = Matrix.Identity(4)
bpy.context.view_layer.update()
surface = bpy.data.meshes.new_from_object(subject.evaluated_get(bpy.context.evaluated_depsgraph_get()))
surfaces = [surface]
if full:
    guide = bpy.data.objects["Guide"]
    surfaces.append(bpy.data.meshes.new_from_object(guide.evaluated_get(bpy.context.evaluated_depsgraph_get())))
for i, v in enumerate((.43,.278,.331,.23,.33,.53,.165,.058)):
    clay = bpy.data.materials.new("Clay %d" % i)
    shader = clay.node_tree.nodes.get("Principled BSDF")
    shader.inputs['Base Color'].default_value = (v*.985,v,v*1.025,1)
    shader.inputs['Roughness'].default_value = .71
    shader.inputs['Specular IOR Level'].default_value = .26
    for part in surfaces:
        if i < len(part.materials):
            part.materials[i] = clay

def add(label, data):
    ob = bpy.data.objects.new(label, data)
    scene.collection.objects.link(ob)
    return ob

def aim(ob, pos):
    ob.location = Vector(pos)
    ob.rotation_euler = (Vector((0,0,0))-ob.location).to_track_quat('-Z','Y').to_euler()

def sun(label, pos, energy, angle):
    d = bpy.data.lights.new(label, "SUN")
    d.energy = energy
    d.angle = radians(angle)
    ob = add(label,d)
    aim(ob,pos)
    return ob

scene.render.engine = "CYCLES"
scene.cycles.samples = 5 if quick else 16
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
scene.cycles.max_bounces = 3
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 1
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = .09
scene.world = bpy.data.worlds.new("Solid study")
nodes = scene.world.node_tree.nodes
links = scene.world.node_tree.links
sky = nodes.get('Background')
mix = nodes.new("ShaderNodeMixRGB")
mix.inputs[1].default_value = (.17,.18,.2,1.)
mix.inputs[2].default_value = (.03,.034,.039,1.)
path = nodes.new("ShaderNodeLightPath")
links.new(path.outputs["Is Camera Ray"],mix.inputs[0])
links.new(mix.outputs[0],sky.inputs[0])
sun("Raking light",(1.06,-1.35,1.77),5.7,31)
sun("Fill",(.85,.96,.13),.68,58)
sun("Edge",(-1.6,1,.95),4.25,32)
cam = add("Orthographic",bpy.data.cameras.new("Orthographic"))
cam.data.type = "ORTHO"
cam.data.clip_end = 1800.
aim(cam,(540,0,0))
cam.location.z = 76.8
scene.camera = cam
scene.render.resolution_percentage = 61 if quick else 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.film_transparent = False
scene.render.use_compositing = False
scene.render.use_sequencer = False
scene.render.use_stamp = False
models = []

def draw(name, scale, height, width_px, height_px, angles):
    for old in models:
        old.hide_render = True
    for index, (yaw, centre) in enumerate(angles):
        for part in surfaces:
            model = add("View.%02d" % index,part)
            model.matrix_world = Matrix.Translation((0.,centre,0.)) @ Matrix.Rotation(radians(yaw),4,'Z')
            models.append(model)
    cam.data.ortho_scale = scale
    cam.location.z = height
    scene.render.resolution_x = width_px
    scene.render.resolution_y = height_px
    scene.render.filepath = str(out/(name+".png"))
    bpy.ops.render.render(write_still=True)
    print("RENDERED",scene.render.filepath,flush=True)

# Match the four cameras of the reference. Keep the old clay studies as
# the baseline, and frame inside both cut planes on the new model.
if full:
    draw("Body_Clay", 272., 84.5, 2176, 1472, [(0,-102.),(-38,-33.),(-90,33.),(180,102.)])
    draw("Head_Clay", 84., 155.5, 1848, 836, [(0,-28.),(-35,0.),(-90,27.)])
else:
    draw("Solid_Model", 161.6, 76.25, 2424, 1092, [(0,-60.),(-38,-17.),(-90,20.),(180,60.)])
if not quick and not full:
    draw("Solid_Model_Detail", 78.8, 88.5, 1892, 1152, [(-38,-18.4),(-142,19.9)])
