"""Bind the validated atlas mesh to the existing Coast rig. Blender 5.2.

blender -b --factory-startup --python-exit-code 1 -P Tools/BikiniRig.py
After baking, repeat with -- --pack to regenerate only the editable file
with the three 4K maps embedded. The FBXs remain geometry-only.

The editable file has one continuous mesh, its original UV map and seams,
and no custom normals. Only the exchange files partition its triangles.
"""
import sys
from pathlib import Path
from unittest.mock import patch

import bpy
import numpy as np
from io_scene_fbx import export_fbx_bin
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "Art" / "Figure"
BAKE = ROOT / "Saved" / "Bikini" / "Bake"
OUT = BAKE.parent / "Rig"
SLOTS = ("Skin", "Swim", "Hair", "Eyes", "Mouth")


def read(items, attr, width, dtype=np.float32):
    values = np.empty((len(items), width), dtype=dtype)
    items.foreach_get(attr, values.ravel())
    return values


def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0., 1.)
    return t*t*(3.-2.*t)


def arms(points, skin):
    """Flood from the forearms below the armpits. Fingers almost touch the hips."""
    _, y, z = points.T
    region = (z > 60.) & (z < 125.5)
    arms = region & (np.abs(y) > 20.) & (z > 95.) & (z < 110.)
    pairs = np.stack([skin, np.roll(skin, -1, axis=1)], axis=-1).reshape(-1, 2)
    i, j = pairs[region[pairs].all(1)].T
    while True:
        previous = arms.sum()
        arms[i[arms[j]]] = True
        arms[j[arms[i]]] = True
        if previous == arms.sum():
            break
    assert (abs(y[arms]) > 13.).all() and z[arms].min() < 71.
    return arms


def fit(points, arm, skin):
    """Register the ankles, knees, hips, wrists and chin in armature space.

    Smooth displacements act on both layers together. Give the wrists room
    to swing past the ties and the chin clearance inside the existing hood.
    """
    x, y, z = points.T
    px = x - 2.45*smooth(32, 11, z) + 1.3*smooth(17, 43, z)*smooth(66, 44, z)
    px -= 2.2*smooth(89, 105, z)*smooth(138, 111, z)
    py = y + np.sign(y)*(1.35*smooth(26, 10, z) + .64*smooth(34, 47, z)*smooth(61, 50, z))
    pz = z + 2.35*smooth(9, 54, z) + .65*smooth(51, 76, z)
    pz -= 1.7*smooth(81, 115, z) + 1.3*smooth(148, 170, z)
    outer = smooth(14.4, 18.5, abs(y))
    lift = smooth(120., 128., z)
    limb = (arm*(1.-lift) + outer*lift)*smooth(139., 111., z)
    px += limb*(x + 3.5 - 5.7*smooth(86., 110., z) - px)
    py += np.sign(y)*4.3*limb
    pz += limb*(z + 3. - 1.7*smooth(85., 125., z) - pz)
    points = np.stack([px, py, pz], axis=-1)
    # Open the pre-existing pinched folds where the arm meets the torso.
    # Restrict the relaxation to the inside of each shoulder socket.
    alpha = .32*smooth(4.8, 1., abs(pz-126.95))
    alpha *= smooth(18.25, 15.5, abs(py))*smooth(12., 13.8, abs(py))
    i, j = skin.ravel(), np.roll(skin, -1, axis=1).ravel()
    ids, counts = np.unique(i, return_counts=True)
    mean = np.column_stack([np.bincount(i, weights=c[j])[ids]/counts for c in points.T])
    points[ids] += alpha[ids, None]*(mean-points[ids])
    return points.astype(np.float32)


def skin_weights(points, arm, bone_names):
    """Match the pelvis/thigh field in CoastFleshCage. Anchor the front
    panel to the pelvis, both shoulder straps to the rib cage and all
    facial features to the head. Each cut ring is on a single bone.
    """
    x, y, z = points.astype(float).T
    d = abs(y)
    front = smooth(-1., 5., x)
    outer = smooth(1.5+1.6*front, 7.+1.4*front, d)
    release = smooth(73.-8.*front, 80.+2.*front, z)
    thigh = smooth(92.+.65*front, 74.-1.5*front, z)*(1.-release*(1.-outer))
    calf = smooth(57.-front, 44.+2.*front, z)
    foot = smooth(13.1, 5.9, z)
    shoulder = smooth(14.35, 18.75, d)*smooth(142., 133., z)
    share = smooth(121., 129., z)
    upper = arm*(1.-share) + shoulder*share
    elbow = smooth(116.5, 106.5, z)
    wrist = smooth(93., 86., z)
    spine = smooth(100., 113., z)
    neck = smooth(140., 145., z)
    head = np.maximum(smooth(145., 149.5, z), smooth(3., 5., x)*smooth(146., 147.5, z))
    columns = {
        "root": np.zeros(len(x)),
        "pelvis": (1.-upper)*(1.-spine-thigh),
        "spine": (1.-upper)*(spine-neck),
        "neck": (1.-upper)*(neck-head),
        "head": (1.-upper)*head,
    }
    for side, sel in (("_l", y > 0.), ("_r", y <= 0.)):
        leg = sel*(1.-upper)
        columns["thigh"+side] = leg*(thigh-calf)
        columns["calf"+side] = leg*(calf-foot)
        columns["foot"+side] = leg*foot
        columns["upperarm"+side] = sel*upper*(1.-elbow)
        columns["lowerarm"+side] = sel*upper*(elbow-wrist)
        columns["hand"+side] = sel*upper*wrist

    assert set(columns) == set(bone_names)
    weights = np.column_stack([columns[n] for n in bone_names])
    assert weights.min() > -1.e-7 and np.allclose(weights.sum(1), 1.)
    weights[weights < 1.e-5] = 0.
    weights /= weights.sum(1, keepdims=True)
    return weights.astype(np.float32)


def wetness(points, faces, arm):
    """Two revolutions per leg, four around the waist, V in 32 cm tiles.

    As in Figure.py and Follower.py, unwrap each triangle on the short arc.
    Follow the shin center down to the ankle to keep the pole inside the leg.
    """
    p = points[faces].astype(float)
    x, y, z = np.moveaxis(p, -1, 0)
    side = np.where(y.mean(1, keepdims=True) >= 0., 1., -1.)
    cx = .25 - 5.9*smooth(56., 25., z)
    cy = (8.8 - 1.85*smooth(50., 12., z))*smooth(137., 116., z)
    near = np.pi*.5 - np.arctan2(x-cx, side*y-cy)
    far = np.arctan2(side*y+cy, x-cx)
    u = 2.+side*(near+far)/np.pi
    upper = (arm[faces].sum(1) >= 2) | ((abs(y.mean(1)) > 15.) & (z.mean(1) > 125.))
    ay = np.interp(z, [74, 89, 111, 127, 139], [23.8, 24.5, 22., 19., 17.])
    ax = np.interp(z, [74, 89, 111, 127, 139], [9., 7.5, -4., -3., -2.])
    u = np.where(upper[:, None], np.arctan2(y-side*ay, x-ax)/np.pi+side*.83, u)
    u -= 2.*np.rint((u-u[:, :1])*.5)
    uv = np.stack((u, z/32.), axis=-1)
    edges = uv[:, 1:] - uv[:, :1]
    area = abs(edges[:, 0, 0]*edges[:, 1, 1] - edges[:, 0, 1]*edges[:, 1, 0])
    # Sole, fingertips and poles. Use the most stable planar projection.
    poles = (area < 1.e-8) | (np.ptp(u, axis=1) > .85)
    normal = np.cross(p[:, 1]-p[:, 0], p[:, 2]-p[:, 0])
    dominant = abs(normal).argmax(1)
    for axis in range(3):
        mask = poles & (dominant == axis)
        uv[mask] = p[mask][:, :, [i for i in range(3) if i != axis]] / 32.
    return uv.astype(np.float32)


def bind(ob, rig, weights):
    ob.parent = rig
    ob.modifiers.new("Skeleton", 'ARMATURE').object = rig
    groups = [ob.vertex_groups.new(name=b.name) for b in rig.data.bones]
    for vi, gi in zip(*np.nonzero(weights)):
        groups[gi].add([int(vi)], float(weights[vi, gi]), 'REPLACE')


def source():
    bpy.ops.wm.open_mainfile(filepath=str(BAKE / "LowUV.blend"), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = .01
    scene.unit_settings.length_unit = 'CENTIMETERS'
    with bpy.data.libraries.load(str(REFERENCE / "Figure.blend")) as (_, data):
        data.objects = ["Armature"]
    rig, = data.objects
    scene.collection.objects.link(rig)
    assert rig.name == "Armature" and len(rig.data.bones) == 17
    ob = bpy.data.objects["BikiniLow"]
    mesh = ob.data
    assert tuple(m.name for m in mesh.materials) == SLOTS
    assert len(mesh.uv_layers) == 1 and not mesh.has_custom_normals
    assert not ob.parent and not ob.vertex_groups and not ob.modifiers
    assert len(mesh.loops) == 3*len(mesh.polygons)
    points = read(mesh.vertices, "co", 3).astype(float)
    points = points[:, [1, 0, 2]] * (-1., 1., 1.) * (170./points[:, 2].max())
    faces = read(mesh.loops, "vertex_index", 1, np.int32).reshape(-1, 3)
    material = read(mesh.polygons, "material_index", 1, np.int32).ravel()
    arm = arms(points, faces[material == 0])
    points = fit(points, arm, faces[material == 0])
    mesh.vertices.foreach_set("co", points.ravel())
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    mesh.edges.foreach_set("use_edge_sharp", np.zeros(len(mesh.edges), bool))
    mesh.update()
    # One overlapping pair of tiny opposing hair faces has an exactly
    # cancelling normal. Lift the shared edge tip 0.25 mm to unfold it.
    folded = np.linalg.norm(read(mesh.vertex_normals, "vector", 3), axis=1) < .5
    assert (material[folded[faces].any(1)] == 2).all()
    points[folded, 2] += .025
    mesh.vertices.foreach_set("co", points.ravel())
    mesh.uv_layers.new(name="Wetness", do_init=False).uv.foreach_set(
        "vector", wetness(points, faces, arm).ravel())
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    mesh.update()
    weights = skin_weights(points, arm, rig.data.bones.keys())
    bind(ob, rig, weights)
    z = points[faces, 2].mean(1)
    main = (material == 0) & ~arm[faces].any(1) & (z > 39.) & (z < 114.5)
    main |= (material == 1) & (z < 108.)
    mesh.attributes.new("Figure", 'BOOLEAN', 'FACE').data.foreach_set("value", main)
    bpy.context.view_layer.update()
    return rig, ob, points, faces, material, weights, main


def pack_maps(mesh):
    """One packed image per channel set, shared across the five materials."""
    maps = {}
    for name in ("BaseColor", "Normal", "ORM"):
        image = bpy.data.images.load(str(BAKE / (name+".png")))
        assert tuple(image.size) == (4096, 4096)
        image.colorspace_settings.name = "sRGB" if name == "BaseColor" else "Non-Color"
        image.pack()
        image.filepath_raw = "//"+name+".png"
        image.packed_files[0].filepath = image.filepath_raw
        maps[name] = image
    for material in mesh.materials:
        tree = material.node_tree
        nodes, link = tree.nodes, tree.links.new
        shader = nodes["Principled BSDF"]
        shader.location = (0, 330)
        nodes["Material Output"].location = (360, 330)
        uv = nodes.new("ShaderNodeUVMap")
        uv.uv_map = mesh.uv_layers[0].name
        uv.location = (-980, 80)
        textures = {}
        for name, y in (("BaseColor", 440), ("ORM", 105), ("Normal", -230)):
            tex = nodes.new("ShaderNodeTexImage")
            tex.image = maps[name]
            tex.location = (-730, y)
            link(uv.outputs["UV"], tex.inputs["Vector"])
            textures[name] = tex
        link(textures["BaseColor"].outputs["Color"], shader.inputs["Base Color"])
        channels = nodes.new("ShaderNodeSeparateColor")
        channels.location = (-335, 90)
        link(textures["ORM"].outputs["Color"], channels.inputs["Color"])
        link(channels.outputs["Green"], shader.inputs["Roughness"])
        link(channels.outputs["Blue"], shader.inputs["Metallic"])
        normal = nodes.new("ShaderNodeNormalMap")
        normal.location = (-335, -195)
        normal.uv_map = mesh.uv_layers[0].name
        link(textures["Normal"].outputs["Color"], normal.inputs["Color"])
        link(normal.outputs["Normal"], shader.inputs["Normal"])
        nodes.active = textures["BaseColor"]


def save_source(ob, pack):
    if pack:
        pack_maps(ob.data)
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    for area in bpy.context.screen.areas:
        if area.type == 'VIEW_3D':
            view = area.spaces.active
            view.shading.color_type = 'TEXTURE' if pack else 'MATERIAL'
            view.region_3d.view_location = (0., 0., 85.)
            view.region_3d.view_rotation = Vector((-1., 0., 0.)).to_track_quat('-Z', 'Y')
            view.region_3d.view_distance = 260.
            view.region_3d.view_perspective = 'ORTHO'
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "BikiniRig.blend"), compress=True,
                                relative_remap=False)


def smooth_frames(mesh):
    """Calculate angle-weighted normals and MikkTSpace frames before the cut."""
    assert mesh.normals_domain == 'POINT'
    normal = read(mesh.vertex_normals, "vector", 3)
    assert np.allclose(np.linalg.norm(normal, axis=1), 1.)
    indices = read(mesh.loops, "vertex_index", 1, np.int32).reshape(-1, 3)
    uv, tangent, bitangent = [], [], []
    for name in mesh.uv_layers.keys():
        mesh.calc_tangents(uvmap=name)
        uv.append(read(mesh.uv_layers[name].uv, "vector", 2).reshape(-1, 3, 2))
        t = read(mesh.loops, "tangent", 3).reshape(-1, 3, 3)
        b = read(mesh.loops, "bitangent", 3).reshape(-1, 3, 3)
        # MikkTSpace can return zero at a few corners where the tangent
        # cancels across a fold. Project the local UV derivative instead.
        for i, j in np.argwhere(np.linalg.norm(t, axis=2) < .5):
            pos = np.array([mesh.vertices[v].co for v in indices[i]])
            du, dv = np.linalg.solve(uv[-1][i, 1:]-uv[-1][i, 0], pos[1:]-pos[0])
            n = normal[indices[i, j]]
            axis = du - n*n.dot(du)
            if np.linalg.norm(axis) < 1.e-7:
                axis = np.cross(dv, n)
            t[i, j] = axis/np.linalg.norm(axis)
            second = np.cross(n, t[i, j])
            b[i, j] = second if second.dot(dv) >= 0. else -second
        tangent.append(t)
        bitangent.append(b)
    mesh.free_tangents()
    return normal, np.array(uv), np.array(tangent), np.array(bitangent)


def export(name, keep, source_mesh, rig, points, faces, material, weights, frames):
    ids, indices = np.unique(faces[keep], return_inverse=True)
    indices = indices.reshape(-1, 3)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points[ids].tolist(), [], indices.tolist())
    for i in np.unique(material[keep]):
        mesh.materials.append(source_mesh.materials[i])
    mesh.polygons.foreach_set("material_index", material[keep])
    mesh.polygons.foreach_set("use_smooth", np.ones(len(indices), bool))
    normals, uv, tangents, bitangents = frames
    for i, layer in enumerate(source_mesh.uv_layers):
        mesh.uv_layers.new(name=layer.name, do_init=False).uv.foreach_set(
            "vector", uv[i, keep].ravel())
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    mesh.update()
    assert mesh.normals_domain == 'POINT'
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    bind(ob, rig, weights[ids])
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    ob.select_set(True)

    # Blender otherwise recomputes MikkTSpace independently on each open
    # edge and compresses custom normals in different local frames. Supply
    # the original float arrays to Blender's FBX writer for this call only.
    arrays = {
        b"Normals": [normals[ids]],
        b"Tangents": list(tangents[:, keep]),
        b"Binormals": list(bitangents[:, keep]),
    }
    original = export_fbx_bin.elem_data_single_float64_array

    def write_frame(elem, key, values):
        if key in arrays:
            source = arrays[key].pop(0)
            assert source.size == values.size and np.isfinite(source).all()
            values = np.ascontiguousarray(source, dtype=np.float64).ravel()
        return original(elem, key, values)

    with patch.object(export_fbx_bin, "elem_data_single_float64_array", write_frame):
        bpy.ops.export_scene.fbx(filepath=str(OUT / (name + ".fbx")), use_selection=True,
            object_types={'ARMATURE', 'MESH'}, global_scale=1., apply_unit_scale=True,
            apply_scale_options='FBX_SCALE_NONE', axis_forward='X', axis_up='Z',
            use_space_transform=False, bake_space_transform=False, use_triangles=True,
            use_mesh_modifiers=False, mesh_smooth_type='FACE', use_tspace=True,
            use_armature_deform_only=False, add_leaf_bones=False, bake_anim=False)
    assert not any(arrays.values())


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    rig, ob, points, faces, material, weights, main_faces = source()
    pack = "--pack" in sys.argv
    save_source(ob, pack)
    if pack:
        return
    frames = smooth_frames(ob.data)
    for name, keep in (("Figure", main_faces), ("Guide", ~main_faces)):
        export(name, keep, ob.data, rig, points, faces, material, weights, frames)


if __name__ == "__main__":
    main()
